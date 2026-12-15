"""Bo nho hoi thoai: checkpoint LangGraph trong Postgres db `agent`.

Thread key noi bo = "<sub>:<thread_id>" nen nguoi nay khong doc duoc thread nguoi kia.
Bang checkpoint do B quan ly bang migration rieng, khong nhet vao script init cua A
(script do chi chay khi volume rong).
"""

from __future__ import annotations

import os
from typing import Any


def thread_key(sub: str, thread_id: str) -> str:
    return f"{sub}:{thread_id}"


def owner_of(key: str) -> str:
    return key.split(":", 1)[0]


def is_owner(key: str, sub: str) -> bool:
    return owner_of(key) == sub


def checkpointer_dsn() -> str:
    dsn = os.environ.get("AGENT_DB_DSN")
    if not dsn:
        raise RuntimeError("Thieu AGENT_DB_DSN (db `agent`, role `agent_state`)")
    return dsn


def build_checkpointer() -> Any:
    """PostgresSaver that. Goi `.setup()` mot lan de tao bang checkpoint."""
    from langgraph.checkpoint.postgres import PostgresSaver

    saver = PostgresSaver.from_conn_string(checkpointer_dsn())
    return saver
