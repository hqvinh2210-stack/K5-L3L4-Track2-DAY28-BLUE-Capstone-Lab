"""Noi agent-api voi Langfuse.

Trace la bat buoc o CP6 nhung KHONG duoc lam hong duong chay chinh: neu thieu khoa
hoac Langfuse chet thi agent van tra loi, chi mat trace.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from shared.contracts.identity import Claims

PUBLIC_KEY = "LANGFUSE_PUBLIC_KEY"
SECRET_KEY = "LANGFUSE_SECRET_KEY"
# Ten trace la HOP DONG: bo test cua ca hai vai tim trace ten nay.
TRACE_NAME = "agent-chat"


def tracing_enabled(env: Mapping[str, str] | None = None) -> bool:
    """Chi bat khi co du ca hai khoa; thieu mot cai coi nhu tat."""
    env = os.environ if env is None else env
    return bool(env.get(PUBLIC_KEY, "").strip() and env.get(SECRET_KEY, "").strip())


def build_callbacks(env: Mapping[str, str] | None = None) -> list[Any]:
    """Tra ve callback LangChain cho Langfuse, hoac rong neu chua cau hinh."""
    if not tracing_enabled(env):
        return []
    try:
        from langfuse.langchain import CallbackHandler
    except ImportError:  # pragma: no cover - chi xay ra khi thieu goi
        return []
    return [CallbackHandler()]


def trace_metadata(claims: Claims, thread_key: str, kind: str) -> dict[str, Any]:
    """Gan nguoi dung, phien va vai tro vao trace de loc duoc tren UI.

    thread_key da la bam cua (sub, thread_id) nen khong lo ra id hoi thoai tho.
    """
    return {
        # `run_name` cua LangChain KHONG tro thanh ten trace tren Langfuse: ten trace
        # phai dat bang `langfuse_trace_name`, nguoc lai trace vao voi ten rong.
        "langfuse_trace_name": TRACE_NAME,
        "langfuse_user_id": claims.sub,
        "langfuse_session_id": thread_key,
        "langfuse_tags": [f"role:{claims.role}", f"kind:{kind}"],
        "role": claims.role,
    }


def run_config(
    claims: Claims,
    thread_key: str,
    kind: str,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Config cho graph.ainvoke: thread_id cho checkpoint, callback cho trace."""
    config: dict[str, Any] = {
        "configurable": {"thread_id": thread_key},
        "run_name": TRACE_NAME,
    }
    callbacks = build_callbacks(env)
    if callbacks:
        config["callbacks"] = callbacks
        config["metadata"] = trace_metadata(claims, thread_key, kind)
    return config


def flush(env: Mapping[str, str] | None = None) -> None:
    """Day not trace con treo. Nuot moi loi: trace hong khong duoc lam hong cau tra loi."""
    if not tracing_enabled(env):
        return
    try:
        from langfuse import get_client

        get_client().flush()
    except Exception:  # co y nuot: trace hong khong duoc lam hong cau tra loi
        return


__all__ = [
    "TRACE_NAME",
    "build_callbacks",
    "flush",
    "run_config",
    "trace_metadata",
    "tracing_enabled",
]
