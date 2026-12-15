import json
from pathlib import Path

import pytest
from qdrant_client import QdrantClient, models

from services.pipeline import documents
from services.pipeline.storage import Lake
from shared.contracts.documents import SourceDocument
from shared.role_a.knowledge import COLLECTION, DIMENSIONS, document_filter


def test_document_snapshot_edit_delete_and_restore(tmp_path: Path) -> None:
    source = tmp_path / "policies"
    source.mkdir()
    path = source / "docs.json"
    lake = Lake(tmp_path / "lake")
    first = {
        "id": "DOC-TEST-01",
        "title": "Doc",
        "min_role": "viewer",
        "category": "credit",
        "content": "First version",
    }
    restricted = first | {"id": "DOC-TEST-02", "min_role": "analyst"}
    for index, snapshot in enumerate(
        ([first, restricted], [first | {"content": "Second"}], [first, restricted])
    ):
        path.write_text(json.dumps(snapshot), encoding="utf-8")
        assert documents.bronze(lake, source) == (True, len(snapshot))
        documents.silver(lake)
        version, rows = documents.validate(lake)
        assert version == index
        assert rows == [SourceDocument.model_validate(row) for row in snapshot]
        lake.put(documents.INDEXED, {"bronze_version": version})
        assert documents.bronze(lake, source) == (False, len(snapshot))


def test_policy_corpus_covers_roles() -> None:
    records = json.loads(Path("seed/policies/policies.json").read_text(encoding="utf-8"))
    validated = [SourceDocument.model_validate(record) for record in records]
    assert len({item.id for item in validated}) >= 40
    assert {item.min_role for item in validated} == {"viewer", "analyst", "admin"}


def test_document_index_enforces_roles_and_removes_deleted_points(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "sources"
    root.mkdir()
    path = root / "policies.json"
    public = {
        "id": "DOC-TEST-01",
        "category": "credit",
        "title": "Public",
        "content": "Public policy",
        "min_role": "viewer",
    }
    private = public | {"id": "DOC-TEST-02", "title": "Reserved", "min_role": "analyst"}
    client = QdrantClient(":memory:")
    vector = [1.0] + [0.0] * (DIMENSIONS - 1)
    original_close = client.close
    monkeypatch.setattr(client, "close", lambda: None)
    monkeypatch.setattr(documents, "qdrant", lambda: client)
    monkeypatch.setattr(documents, "embed_texts", lambda texts, key: [vector for _ in texts])
    lake = Lake(tmp_path / "lake")

    def index(records: list[dict[str, str]]) -> None:
        path.write_text(json.dumps(records), encoding="utf-8")
        documents.bronze(lake, root)
        documents.silver(lake)
        assert documents.index(lake) == (True, len(records))

    try:
        index([public, private])
        visible = client.query_points(
            COLLECTION, query=vector, query_filter=document_filter("viewer")
        ).points
        # Moi tai lieu co hai diem (toan van va chi tieu de) nen gop trung theo doc_id.
        assert sorted({point.payload["doc_id"] for point in visible}) == [public["id"]]
        by_id, _ = client.scroll(
            COLLECTION, scroll_filter=document_filter("viewer", doc_id=private["id"])
        )
        assert not by_id
        index([private])
        assert (
            client.count(
                COLLECTION,
                count_filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="doc_id", match=models.MatchValue(value=public["id"])
                        )
                    ]
                ),
            ).count
            == 0
        )
    finally:
        original_close()
