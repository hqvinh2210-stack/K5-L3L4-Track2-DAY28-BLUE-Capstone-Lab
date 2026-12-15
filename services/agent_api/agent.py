"""Dung agent LangChain: cong cu MCP da loc vai tro + run_python + ask_research_agent.

Cong cu bi cam theo vai tro KHONG bi an di: thay bang ban "tu choi" tra chuoi
"TU CHOI: ..." va dem metric, de mo hinh biet ly do va noi lai cho nguoi dung.
create_credit_request duoc boc bang hitl_wrapper: tam dung cho nguoi duyet.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any, Final

from services.agent_api.approval import (
    TU_CHOI,
    build_interrupt,
    make_idempotency_key,
    validate_intent,
)
from services.agent_api.metrics import TOOL_DENIED
from services.agent_api.prompt import SYSTEM_PROMPT
from shared.auth.permissions import TOOL_ROLES, is_allowed
from shared.contracts.identity import Role

TU_CHOI_PREFIX: Final[str] = "TU CHOI"

MAX_TOKENS: Final[int] = int(os.environ.get("AGENT_MAX_TOKENS", "8192"))
"""Phai LON: mo hinh dung het token cho suy luan an thi `content` tra ve rong."""


def denial_message(tool: str, role: Role) -> str:
    return (
        f"{TU_CHOI_PREFIX}: vai tro {role} khong duoc goi cong cu {tool}. "
        "Hay noi ro voi nguoi dung rang ho khong du quyen cho thao tac nay."
    )


def denied_tool_names(role: Role) -> list[str]:
    """Cong cu ma vai tro nay bi tu choi (ke ca cong cu cuc bo cua agent)."""
    tat_ca = set(TOOL_ROLES) | {"run_python", "ask_research_agent"}
    return sorted(tool for tool in tat_ca if not is_allowed(tool, role))


def make_denied_tool(tool: str, role: Role) -> Callable[..., str]:
    """Ban thay the cua mot cong cu bi cam: dem metric roi tra ly do bang van ban."""

    def _denied(**_: Any) -> str:
        TOOL_DENIED.labels(tool=tool, role=role).inc()
        return denial_message(tool, role)

    _denied.__name__ = tool
    _denied.__doc__ = f"Cong cu {tool} khong kha dung voi vai tro {role}."
    return _denied


def hitl_wrapper(
    thread_key: str,
    call_tool: Callable[[dict[str, Any]], str],
    interrupt_fn: Callable[[dict[str, Any]], Any],
) -> Callable[[str, int, str], str]:
    """Boc create_credit_request: validate -> hoi nguoi -> chi ghi khi duoc duyet."""

    def _create_credit_request(account_id: str, requested_vnd: int, reason: str) -> str:
        intent, loi = validate_intent(account_id, requested_vnd, reason)
        if intent is None or loi is not None:
            # Tham so sai thi KHONG lam phien nguoi duyet.
            return loi or "THAM SO KHONG HOP LE"

        quyet_dinh = interrupt_fn(build_interrupt(intent).model_dump(mode="json"))
        da_duyet = bool(quyet_dinh.get("approved") if isinstance(quyet_dinh, dict) else quyet_dinh)
        if not da_duyet:
            return TU_CHOI

        return call_tool(
            {
                "account_id": intent.account_id,
                "requested_vnd": intent.requested_vnd,
                "reason": intent.reason,
                "idempotency_key": make_idempotency_key(thread_key, intent),
            }
        )

    return _create_credit_request


def build_model(model_alias: str = "llm") -> Any:
    """Alias `llm` cua LiteLLM, giao thuc OpenAI."""
    from langchain_openai import ChatOpenAI
    from pydantic import SecretStr

    return ChatOpenAI(
        model=model_alias,
        base_url=os.environ.get("LITELLM_BASE_URL", "http://litellm:4000") + "/v1",
        api_key=SecretStr(os.environ.get("LITELLM_KEY_AGENT_API", "")),
        temperature=0,
        timeout=120,
        # max_tokens LON: mo hinh dung het token cho suy luan an thi content rong.
        max_completion_tokens=MAX_TOKENS,
    )


def build_agent(
    tools: list[Any],
    checkpointer: Any,
    model: Any | None = None,
) -> Any:
    from langchain.agents import create_agent

    return create_agent(
        model=model if model is not None else build_model(),
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        checkpointer=checkpointer,
    )
