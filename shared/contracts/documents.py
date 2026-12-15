from typing import Literal

from pydantic import Field

from shared.contracts.base import Contract

Category = Literal["credit", "order", "data", "ops", "privacy", "agent", "vendor"]
DocumentRole = Literal["viewer", "analyst", "admin"]


class SourceDocument(Contract):
    id: str = Field(pattern=r"^DOC-[A-Z0-9]+-[0-9]{2,}$")
    title: str = Field(min_length=1)
    category: Category
    min_role: DocumentRole
    content: str = Field(min_length=1)


class Document(Contract):
    doc_id: str = Field(pattern=r"^DOC-[A-Z0-9]+-[0-9]{2,}$")
    title: str = Field(min_length=1)
    category: Category
    min_role: DocumentRole
    content: str = Field(min_length=1)


class DocumentHit(Document):
    score: float
