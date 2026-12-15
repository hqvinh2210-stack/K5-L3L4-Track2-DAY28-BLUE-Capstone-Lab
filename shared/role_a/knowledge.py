import math
import os
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

import httpx
from qdrant_client import QdrantClient, models

from shared.contracts.documents import Category

DIMENSIONS = 384
COLLECTION = "docs"
Role = Literal["viewer", "analyst", "admin", "research"]
VISIBLE: dict[Role, list[str]] = {
    "viewer": ["viewer"],
    "analyst": ["viewer", "analyst"],
    "admin": ["viewer", "analyst", "admin"],
    "research": ["viewer"],
}


def qdrant() -> QdrantClient:
    return QdrantClient(
        url=os.getenv("QDRANT_URL", "http://qdrant:6333"),
        api_key=os.environ["QDRANT_API_KEY"],
        timeout=20,
    )


def point_id(doc_id: str) -> str:
    return str(uuid5(NAMESPACE_URL, "vin-day28/docs/" + doc_id))


def document_filter(
    role: Role, category: Category | None = None, doc_id: str | None = None
) -> models.Filter:
    conditions: list[models.Condition] = [
        models.FieldCondition(key="min_role", match=models.MatchAny(any=VISIBLE[role])),
    ]
    if category is not None:
        conditions.append(
            models.FieldCondition(key="category", match=models.MatchValue(value=category))
        )
    if doc_id is not None:
        conditions.append(
            models.FieldCondition(key="doc_id", match=models.MatchValue(value=doc_id))
        )
    return models.Filter(must=conditions)


def embed_texts(texts: list[str], key_variable: str) -> list[list[float]]:
    if not texts:
        return []
    key = os.getenv(key_variable)
    if not key:
        raise RuntimeError(f"Configure {key_variable} with a LiteLLM virtual key")
    base = os.getenv("LITELLM_URL", "http://litellm:4000")
    response = httpx.post(
        base + "/v1/embeddings",
        json={"model": "embed", "input": texts},
        headers={"Authorization": f"Bearer {key}"},
        timeout=90,
    )
    response.raise_for_status()
    items = sorted(response.json()["data"], key=lambda item: item["index"])
    if [item["index"] for item in items] != list(range(len(texts))):
        raise ValueError("Embedding response must contain one indexed vector per input")
    vectors = [item["embedding"] for item in items]
    if any(
        len(vector) != DIMENSIONS
        or any(type(value) not in (int, float) or not math.isfinite(value) for value in vector)
        for vector in vectors
    ):
        raise ValueError("Invalid embedding dimensions or values")
    return vectors
