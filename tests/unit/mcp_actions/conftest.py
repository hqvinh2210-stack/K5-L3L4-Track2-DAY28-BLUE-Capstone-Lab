"""DB nhe cho test mcp-actions: SQLite co UNIQUE(idempotency_key) that.

Khong mock tang ghi: idempotency phai duoc rang buoc UNIQUE bao dam, nen test
chay tren DB that (SQLite) de bat duoc loi kiem-roi-ghi.
"""

from __future__ import annotations

import pathlib
import sqlite3
from collections.abc import Iterator

import pytest

from services.mcp_actions.repository import CreditRequestRepository

DDL = """
CREATE TABLE accounts (
    id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    credit_vnd INTEGER NOT NULL CHECK (credit_vnd >= 0)
);
CREATE TABLE credit_requests (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id),
    requested_vnd INTEGER NOT NULL CHECK (requested_vnd > 0),
    reason TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('submitted', 'approved', 'rejected')),
    idempotency_key TEXT NOT NULL UNIQUE,
    updated_at TEXT NOT NULL
);
"""


@pytest.fixture
def db_path(tmp_path: pathlib.Path) -> pathlib.Path:
    path = tmp_path / "capstone.sqlite"
    with sqlite3.connect(path) as connection:
        connection.executescript(DDL)
        connection.execute(
            "INSERT INTO accounts (id, display_name, credit_vnd) VALUES (?, ?, ?)",
            ("C-1042", "Cong ty TNHH Thiet bi Van phong Minh Long", 2_000_000_000),
        )
    return path


@pytest.fixture
def repository(db_path: pathlib.Path) -> Iterator[CreditRequestRepository]:
    yield CreditRequestRepository(
        lambda: sqlite3.connect(db_path),
        accounts_table="accounts",
        requests_table="credit_requests",
        paramstyle="qmark",
    )


def dem_dong(db_path: pathlib.Path) -> int:
    with sqlite3.connect(db_path) as connection:
        row = connection.execute("SELECT count(*) FROM credit_requests").fetchone()
    return int(row[0])
