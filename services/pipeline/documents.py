import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pyarrow as pa
from pydantic import ValidationError
from qdrant_client import models

from services.pipeline.checks import ContractViolation
from services.pipeline.storage import Lake
from shared.contracts.documents import Document, SourceDocument
from shared.role_a.knowledge import (
    COLLECTION,
    DIMENSIONS,
    embed_texts,
    point_id,
    qdrant,
)

BRONZE = "bronze/documents"
SILVER = "silver/documents"
STATE = "state/documents.json"
INDEXED = "state/documents_indexed.json"


def bronze(lake: Lake, root: Path = Path("seed/policies")) -> tuple[bool, int]:
    if not root.is_dir():
        raise LookupError(str(root))
    records: list[object] = []
    for path in sorted(root.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        records.extend(data if isinstance(data, list) else [data])
    snapshot = json.dumps(records, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(snapshot.encode()).hexdigest()
    history = lake.delta(BRONZE)
    if history is not None and digest in history.to_pyarrow_table()["digest"].to_pylist():
        version = history.version()
        previous = lake.get(STATE)
        if previous and previous.get("digest") == digest:
            return (lake.get(INDEXED) or {}).get("bronze_version") != version, len(records)
    version, _ = lake.write(
        BRONZE, pa.table({"digest": [digest], "snapshot_json": [snapshot]}), append=True
    )
    lake.put(STATE, {"digest": digest, "bronze_version": version})
    return True, len(records)


def silver(lake: Lake) -> tuple[bool, int]:
    state = lake.get(STATE)
    if state is None:
        raise LookupError(BRONZE)
    snapshots = lake.read(BRONZE)
    selected = next(row for row in snapshots.to_pylist() if row["digest"] == state["digest"])
    rows = [
        {"document_json": json.dumps(item, sort_keys=True, ensure_ascii=False)}
        for item in json.loads(selected["snapshot_json"])
    ]
    data = pa.Table.from_pylist(rows, schema=pa.schema([("document_json", pa.string())]))
    version, changed = lake.write(SILVER, data)
    lake.put(STATE, {**state, "silver_version": version})
    return changed, len(rows)


def validate(lake: Lake) -> tuple[int, list[SourceDocument]]:
    state = lake.get(STATE) or {}
    if "silver_version" not in state:
        raise LookupError(SILVER)
    bronze_version = int(str(state["bronze_version"]))
    validated = []
    seen = set()
    failed: list[dict[str, str | int]] = []
    for index, raw in enumerate(lake.read(SILVER, int(str(state["silver_version"]))).to_pylist()):
        try:
            doc = SourceDocument.model_validate_json(raw["document_json"])
        except ValidationError as error:
            fields = ", ".join(".".join(map(str, item["loc"])) for item in error.errors())
            failed.append({"id": f"document_row_{index}", "violations": 1, "fields": fields})
            continue
        if doc.id in seen:
            failed.append({"id": f"duplicate_{doc.id}", "violations": 1})
        else:
            validated.append(doc)
            seen.add(doc.id)
    if not validated:
        failed.append({"id": "documents_not_empty", "violations": 1})
    report = {
        "checked_at": datetime.now(UTC).isoformat(),
        "bronze_version": bronze_version,
        "failed": failed,
        "rows": len(validated),
    }
    lake.put(f"contracts/documents/{bronze_version}.json", report)
    if failed:
        lake.put(f"quarantine/documents/{bronze_version}.json", report)
        raise ContractViolation(failed)
    return bronze_version, validated


def index(lake: Lake) -> tuple[bool, int]:
    version, documents = validate(lake)
    if (lake.get(INDEXED) or {}).get("bronze_version") == version:
        return False, len(documents)
    points = []
    for start in range(0, len(documents), 16):
        batch = documents[start : start + 16]
        # Model embedding dung mean pooling nen van ban cang dai thi tin hieu cua tieu de
        # cang bi pha loang: tai lieu ngan khong lien quan co the xep tren tai lieu dung.
        # Vi vay moi tai lieu luu hai vector cung payload: mot cho tieu de + noi dung,
        # mot chi cho tieu de. search_documents gop lai va lay diem cao nhat theo doc_id.
        toan_van = embed_texts([f"{d.title}\n{d.content}" for d in batch], "PIPELINE_LITELLM_KEY")
        chi_tieu_de = embed_texts([d.title for d in batch], "PIPELINE_LITELLM_KEY")
        for doc, vector, vector_tieu_de in zip(batch, toan_van, chi_tieu_de, strict=True):
            payload = Document(
                doc_id=doc.id,
                title=doc.title,
                content=doc.content,
                category=doc.category,
                min_role=doc.min_role,
            ).model_dump(mode="json")
            points.append(
                models.PointStruct(id=point_id(doc.id), vector=vector, payload=payload)
            )
            points.append(
                models.PointStruct(
                    id=point_id(doc.id + "#title"), vector=vector_tieu_de, payload=payload
                )
            )
    client = qdrant()
    try:
        if not client.collection_exists(COLLECTION):
            client.create_collection(
                COLLECTION,
                vectors_config=models.VectorParams(
                    size=DIMENSIONS,
                    distance=models.Distance.COSINE,
                ),
            )
        for key in ("doc_id", "category", "min_role"):
            client.create_payload_index(
                COLLECTION, key, models.PayloadSchemaType.KEYWORD, wait=True
            )
        client.upsert(COLLECTION, points=points, wait=True)
        client.delete(
            COLLECTION,
            models.Filter(must_not=[models.HasIdCondition(has_id=[point.id for point in points])]),
            wait=True,
        )
    finally:
        client.close()
    lake.put(INDEXED, {"bronze_version": version, "rows": len(documents)})
    return True, len(documents)
