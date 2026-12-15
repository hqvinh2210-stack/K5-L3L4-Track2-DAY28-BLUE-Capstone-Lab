"""Danh tinh va vai tro. Nguon su that: docs/API-SPEC.md muc "Danh tinh va vai tro"."""

from typing import Literal, get_args

from pydantic import Field

from shared.contracts.base import Contract

Role = Literal["viewer", "analyst", "admin", "research"]

ROLES: frozenset[str] = frozenset(get_args(Role))

ISSUER: Literal["vin-day28"] = "vin-day28"


class Claims(Contract):
    """Claims bat buoc cua JWT sau khi da verify."""

    iss: Literal["vin-day28"] = ISSUER
    sub: str = Field(min_length=1)
    role: Role
    iat: int = Field(ge=0)
    exp: int = Field(ge=0)
