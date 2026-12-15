"""Hop dong cua research-agent (A2A). Nguon su that: docs/API-SPEC.md muc "research-agent"."""

from typing import Annotated

from pydantic import Field

from shared.contracts.base import Contract

DOC_ID_PATTERN = r"^DOC-[A-Z]+-[0-9]+$"

DocId = Annotated[str, Field(pattern=DOC_ID_PATTERN)]


class AgentSkill(Contract):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)


class AgentCard(Contract):
    """Doc duoc khong can token tai /.well-known/agent-card.json."""

    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    url: str = Field(min_length=1)
    version: str = Field(min_length=1)
    skills: list[AgentSkill] = Field(min_length=1)
    capabilities: dict[str, bool]


class ResearchAnswer(Contract):
    answer: str = Field(min_length=1)
    sources: list[DocId] = Field(min_length=1)
