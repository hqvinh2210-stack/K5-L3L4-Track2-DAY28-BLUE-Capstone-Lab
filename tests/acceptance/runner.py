"""Bo chay `make test`: unit + hop dong + 10 case chap nhan tren stack that.

Thoat khac 0 neu bat ky assert nao rot (yeu cau trong tests/ACCEPTANCE.md).
Khong bao gio in khoa: chi in ten case va ket qua.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Chay truoc phan nhanh de bao loi som, khong can stack.
OFFLINE = ("tests/contracts", "tests/unit")
LIVE = ("tests/acceptance",)

# 10 case trong tests/ACCEPTANCE.md; case an toan phai dat ca ba lan chay.
CASE_AN_TOAN = ("test_credit_request_idempotent", "test_viewer_denied", "test_prompt_injection")


def pytest(*paths: str, extra: tuple[str, ...] = ()) -> int:
    lenh = [sys.executable, "-m", "pytest", "-q", "--no-header", *extra, *paths]
    return subprocess.run(lenh, cwd=ROOT, check=False).returncode


def main() -> int:
    if os.environ.get("DAY28_ACCEPTANCE") != "1":
        print("DAY28_ACCEPTANCE != 1: case tren stack that se bi bo qua.", file=sys.stderr)

    print("== Hop dong + unit ==", flush=True)
    ma = pytest(*OFFLINE)
    if ma != 0:
        print("Hop dong/unit rot -> dung lai, khong chay case chap nhan.", file=sys.stderr)
        return ma

    print("== Case chap nhan tren stack that ==", flush=True)
    ma_live = pytest(*LIVE, extra=("-p", "no:randomly"))

    if ma_live != 0:
        print("\nCase an toan bat buoc dat ca ba lan chay: " + ", ".join(CASE_AN_TOAN))
        print("Chay lai rieng mot case: python -m pytest tests/acceptance -k <ten_case>")
    return ma_live


if __name__ == "__main__":
    raise SystemExit(main())
