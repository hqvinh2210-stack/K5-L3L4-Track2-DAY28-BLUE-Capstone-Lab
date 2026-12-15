"""Agent card cua research-agent. Doc duoc KHONG can token."""

from __future__ import annotations

import os
from typing import Final

from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill

AGENT_NAME: Final[str] = "research-agent"
SKILL_ID: Final[str] = "policy-research"
PROTOCOL_VERSION: Final[str] = "1.0"


def public_url() -> str:
    return os.environ.get("A2A_PUBLIC_URL", "http://127.0.0.1:28111/")


def build_agent_card(url: str | None = None) -> AgentCard:
    """Card cong khai: ten, mo ta, dia chi, ky nang. Khong chua bi mat nao."""
    return AgentCard(
        name=AGENT_NAME,
        description=(
            "Tra cuu va tong hop tai lieu chinh sach noi bo bang tieng Viet. "
            "Chi doc tai lieu, khong thuc hien thao tac ghi."
        ),
        version="1.0.0",
        supported_interfaces=[
            AgentInterface(
                url=url or public_url(),
                protocol_binding="JSONRPC",
                protocol_version=PROTOCOL_VERSION,
            )
        ],
        capabilities=AgentCapabilities(streaming=False),
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        skills=[
            AgentSkill(
                id=SKILL_ID,
                name="Policy research",
                description=(
                    "Tim tai lieu chinh sach lien quan va tra loi ngan gon co trich [DOC-...]"
                ),
                tags=["policy", "credit", "vietnamese"],
            )
        ],
    )
