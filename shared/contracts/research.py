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
    tags: list[str] = Field(default_factory=list)


class AgentInterfaceInfo(Contract):
    url: str = Field(min_length=1)
    protocol_binding: str = Field(min_length=1)


class AgentCard(Contract):
    """Doc duoc khong can token tai /.well-known/agent-card.json.

    Hinh dang theo A2A v1: dia chi nam trong `supported_interfaces`, khong phai
    mot truong `url` o cap ngoai cung.
    """

    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    version: str = Field(min_length=1)
    supported_interfaces: list[AgentInterfaceInfo] = Field(min_length=1)
    skills: list[AgentSkill] = Field(min_length=1)
    capabilities: dict[str, bool]

    @property
    def url(self) -> str:
        return self.supported_interfaces[0].url


class ResearchAnswer(Contract):
    answer: str = Field(min_length=1)
    sources: list[DocId] = Field(min_length=1)
