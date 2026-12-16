"""Bo nho hoi thoai: checkpoint LangGraph trong Postgres db `agent`.

Thread key noi bo = "<sub>:<thread_id>" nen nguoi nay khong doc duoc thread nguoi kia.
Bang checkpoint do B quan ly bang migration rieng, khong nhet vao script init cua A
(script do chi chay khi volume rong).
"""

from __future__ import annotations

import os
from typing import Any, Final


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


PSYCOPG_KWARGS: Final[dict[str, Any]] = {"autocommit": True, "prepare_threshold": 0}
"""langgraph-checkpoint-postgres yeu cau autocommit + khong prepare; row_factory them sau."""


def setup_checkpoint_tables() -> None:
    """Tao bang checkpoint MOT LAN bang ket noi DONG BO.

    Tach khoi `build_checkpointer` vi ban async cua `setup()` can event loop, con buoc
    nay chi can chay mot lan luc khoi dong va an toan khi goi lai (idempotent).
    """
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg import Connection
    from psycopg.rows import dict_row

    with Connection.connect(checkpointer_dsn(), row_factory=dict_row, **PSYCOPG_KWARGS) as conn:
        PostgresSaver(conn).setup()


def build_checkpointer() -> tuple[Any, Any]:
    """`(saver, pool)`: AsyncPostgresSaver tren AsyncConnectionPool.

    PHAI goi TRONG event loop dang chay: `AsyncPostgresSaver.__init__` tu goi
    `asyncio.get_running_loop()`. Graph chay bang `ainvoke` nen checkpointer phai la
    ban async - ban dong bo khong cai `aget_tuple`.
    """
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from psycopg import AsyncConnection
    from psycopg.rows import dict_row
    from psycopg_pool import AsyncConnectionPool

    pool: AsyncConnectionPool[AsyncConnection[dict[str, Any]]] = AsyncConnectionPool(
        conninfo=checkpointer_dsn(),
        min_size=1,
        max_size=5,
        open=False,
        kwargs={"row_factory": dict_row, **PSYCOPG_KWARGS},
    )
    return AsyncPostgresSaver(pool), pool
