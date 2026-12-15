from pydantic import Field

from shared.contracts.base import Contract


class AccountFacts(Contract):
    account_id: str = Field(pattern=r"^C-[0-9]+$")
    credit_vnd: int = Field(ge=0)
    confirmed_count: int = Field(ge=0)
    confirmed_total_vnd: int = Field(ge=0)
    open_request_count: int = Field(ge=0)
    gold_version: int = Field(ge=0)


class RegionFacts(Contract):
    region: str
    account_count: int = Field(ge=0)
    credit_vnd: int = Field(ge=0)
    confirmed_count: int = Field(ge=0)
    confirmed_total_vnd: int = Field(ge=0)
    open_request_count: int = Field(ge=0)
    gold_version: int = Field(ge=0)
