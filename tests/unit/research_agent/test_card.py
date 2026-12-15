"""Spec 06: card cong khai, co skill policy-research, khong chua bi mat."""

from __future__ import annotations

import json

from google.protobuf.json_format import MessageToJson

from services.research_agent.card import SKILL_ID, build_agent_card
from shared.contracts.research import AgentCard as CardContract
from shared.contracts.research import AgentInterfaceInfo, AgentSkill


def test_card_co_du_thong_tin_cong_khai() -> None:
    card = json.loads(MessageToJson(build_agent_card("http://127.0.0.1:28111/")))

    assert card["name"] == "research-agent"
    assert card["supportedInterfaces"][0]["url"] == "http://127.0.0.1:28111/"
    assert [skill["id"] for skill in card["skills"]] == [SKILL_ID]
    assert card["version"]


def test_card_khong_lo_bi_mat() -> None:
    raw = MessageToJson(build_agent_card()).lower()
    for cam in ("token", "secret", "api_key", "apikey", "password", "sk-"):
        assert cam not in raw


def test_card_khop_hop_dong_cua_b() -> None:
    card = json.loads(MessageToJson(build_agent_card("http://127.0.0.1:28111/")))
    hop_dong = CardContract(
        name=card["name"],
        description=card["description"],
        version=card["version"],
        supported_interfaces=[
            AgentInterfaceInfo(url=giao_dien["url"], protocol_binding=giao_dien["protocolBinding"])
            for giao_dien in card["supportedInterfaces"]
        ],
        skills=[
            AgentSkill(
                id=skill["id"],
                name=skill["name"],
                description=skill["description"],
                tags=list(skill.get("tags", [])),
            )
            for skill in card["skills"]
        ],
        capabilities={"streaming": bool(card["capabilities"].get("streaming", False))},
    )
    assert hop_dong.url == "http://127.0.0.1:28111/"
