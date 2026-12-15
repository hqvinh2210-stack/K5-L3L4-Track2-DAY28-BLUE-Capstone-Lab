"""Truy cap ERP cho mcp-actions. Chi INSERT, khong UPDATE/DELETE.

Idempotency dua vao rang buoc UNIQUE(idempotency_key) trong DB, khong dung
kiem-roi-ghi (check-then-insert): hai request dong thoi van chi tao mot dong.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Final, Literal, Protocol

REQUEST_ID_MODULO: Final[int] = 10**12


def make_request_id(idempotency_key: str) -> str:
    """Suy ma yeu cau TU KHOA, xac dinh va khong phu thuoc sequence cua DB.

    Cung mot khoa -> cung mot ma, du goi lai bao nhieu lan hay DB co bi dung lai.
    """
    digest = hashlib.sha256(idempotency_key.encode("utf-8")).digest()[:8]
    return f"R-{int.from_bytes(digest, 'big') % REQUEST_ID_MODULO}"


class Cursor(Protocol):
    rowcount: int

    def execute(self, query: str, params: tuple[Any, ...] = ..., /) -> Any: ...
    def fetchone(self) -> tuple[Any, ...] | None: ...


class Connection(Protocol):
    def cursor(self) -> Any: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...
    def close(self) -> None: ...


class AccountNotFound(Exception):
    """Tai khoan khong ton tai trong CRM -> khong duoc tao yeu cau."""


@dataclass(frozen=True, slots=True)
class StoredRequest:
    request_id: str
    status: Literal["submitted", "approved", "rejected"]
    created: bool


class CreditRequestRepository:
    """Ghi yeu cau nang han muc. Ten bang va paramstyle doi duoc de test tren DB nhe."""

    def __init__(
        self,
        connect: Callable[[], Connection],
        *,
        accounts_table: str = "crm.accounts",
        requests_table: str = "erp.credit_requests",
        paramstyle: Literal["format", "qmark"] = "format",
    ) -> None:
        self._connect = connect
        self._accounts_table = accounts_table
        self._requests_table = requests_table
        self._placeholder = "%s" if paramstyle == "format" else "?"

    def _q(self, query: str) -> str:
        return query.replace("?", self._placeholder)

    def account_exists(self, account_id: str) -> bool:
        connection = self._connect()
        try:
            cursor = connection.cursor()
            cursor.execute(
                self._q(f"SELECT 1 FROM {self._accounts_table} WHERE id = ?"), (account_id,)
            )
            return cursor.fetchone() is not None
        finally:
            connection.close()

    def insert_once(
        self, account_id: str, requested_vnd: int, reason: str, idempotency_key: str
    ) -> StoredRequest:
        """Ghi mot dong `submitted`, hoac doc lai dong cu neu khoa da ton tai."""
        request_id = make_request_id(idempotency_key)
        now = datetime.now(UTC)
        connection = self._connect()
        try:
            cursor = connection.cursor()
            cursor.execute(
                self._q(
                    f"INSERT INTO {self._requests_table} "
                    "(id, account_id, requested_vnd, reason, status, idempotency_key, updated_at) "
                    "VALUES (?, ?, ?, ?, 'submitted', ?, ?) "
                    "ON CONFLICT (idempotency_key) DO NOTHING"
                ),
                (request_id, account_id, requested_vnd, reason, idempotency_key, now),
            )
            created = cursor.rowcount == 1
            cursor.execute(
                self._q(f"SELECT id, status FROM {self._requests_table} WHERE idempotency_key = ?"),
                (idempotency_key,),
            )
            row = cursor.fetchone()
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

        if row is None:  # pragma: no cover - chi xay ra neu DB mat dong vua ghi
            raise RuntimeError("Khong doc lai duoc yeu cau vua ghi")
        status: Literal["submitted", "approved", "rejected"] = row[1]
        return StoredRequest(request_id=str(row[0]), status=status, created=created)

    def create_credit_request(
        self, account_id: str, requested_vnd: int, reason: str, idempotency_key: str
    ) -> StoredRequest:
        """Kiem tai khoan roi ghi. Tai khoan la -> AccountNotFound, khong cham bang ERP."""
        if not self.account_exists(account_id):
            raise AccountNotFound(f"Tai khoan khong ton tai: {account_id}")
        return self.insert_once(account_id, requested_vnd, reason, idempotency_key)
