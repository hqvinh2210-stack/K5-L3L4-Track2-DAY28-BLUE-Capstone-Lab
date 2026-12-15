"""Hop dong cua sandbox-runner. Nguon su that: docs/API-SPEC.md muc "sandbox-runner"."""

from pydantic import ConfigDict, Field

from shared.contracts.base import Contract

MAX_CODE_LENGTH = 8000
STDOUT_LIMIT = 4000
STDERR_LIMIT = 2000


class RunRequest(Contract):
    code: str = Field(min_length=1, max_length=MAX_CODE_LENGTH)


class RunResult(Contract):
    """stdout/stderr giu NGUYEN VAN ket qua chuong trinh: khong cat khoang trang,
    neu khong se mat dau xuong dong cuoi va test so sanh ket qua se sai."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=False)

    exit_code: int
    timed_out: bool
    stdout: str
    stderr: str
    oom_killed: bool
    runtime: str = Field(min_length=1)
    seconds: float = Field(ge=0)


class Probe(Contract):
    kernel: str = Field(min_length=1)
    runtime: str = Field(min_length=1)
