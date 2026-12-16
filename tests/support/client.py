"""Tien ich goi agent-api that trong bo test chap nhan.

Khong mock gi het: tat ca deu la HTTP den stack dang chay. Su that doi chieu lay tu
SQL (tests/support/truth.py) hoac tu /tools/call, khong bao gio hardcode gia tri.
"""

from __future__ import annotations

import base64
import os
import re
import subprocess
import time
from typing import Any
from urllib.parse import urlencode

from scripts.init_env import ROOT, read_env
from scripts.verify import request
from tests.support.truth import COMPOSE

AGENT_API = os.getenv("AGENT_API_URL", "http://127.0.0.1:28101")
RESEARCH_AGENT = os.getenv("RESEARCH_AGENT_URL", "http://127.0.0.1:28111")
LANGFUSE = os.getenv("LANGFUSE_URL", "http://127.0.0.1:28109")
# Compose day du: can them compose.agents.yaml de restart duoc agent-api.
COMPOSE_FULL = [
    *COMPOSE,
    "-f",
    "compose.agents.yaml",
    "-f",
    "compose.metrics.yaml",
    "-f",
    "compose.tracing.yaml",
]


def env() -> dict[str, str]:
    bien: dict[str, str] = dict(read_env(ROOT / ".env"))
    return bien | dict(os.environ)


def login(username: str) -> str:
    """Lay JWT that qua /auth/login. Mat khau doc tu .env, khong ghi vao test."""
    password = env()[f"{username.upper()}_PASSWORD"]
    result = request(AGENT_API + "/auth/login", body={"username": username, "password": password})
    return str(result["access_token"])


def chat(token: str, message: str, thread_id: str | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"message": message}
    if thread_id is not None:
        body["thread_id"] = thread_id
    result = request(AGENT_API + "/chat", token, body)
    assert isinstance(result, dict)
    return result


def resume(token: str, thread_id: str, approve: bool) -> dict[str, Any] | int:
    """Tra ve than phan hoi, hoac ma loi HTTP neu bi tu choi (vi du viewer: 403)."""
    try:
        result = request(
            AGENT_API + "/chat/resume", token, {"thread_id": thread_id, "approve": approve}
        )
    except Exception as loi:  # urllib nem HTTPError
        code = getattr(loi, "code", None)
        if code is None:
            raise
        return int(code)
    assert isinstance(result, dict)
    return result


def thread(token: str, thread_id: str) -> dict[str, Any]:
    result = request(f"{AGENT_API}/threads/{thread_id}", token)
    assert isinstance(result, dict)
    return result


def tool(token: str, name: str, **args: object) -> Any:
    return request(AGENT_API + "/tools/call", token, {"tool": name, "args": args})["result"]


def sandbox_probe(token: str) -> dict[str, Any]:
    result = request(AGENT_API + "/sandbox/probe", token)
    assert isinstance(result, dict)
    return result


def restart_agent_api(timeout_seconds: int = 180) -> None:
    """Restart that su container agent-api roi cho den khi /health tra loi lai."""
    han = time.monotonic() + timeout_seconds
    subprocess.run(
        [*COMPOSE_FULL, "restart", "agent-api"],
        check=True,
        capture_output=True,
        timeout=timeout_seconds,
    )
    while time.monotonic() < han:
        try:
            if request(AGENT_API + "/health", timeout=5)["status"] == "ok":
                return
        except Exception:  # container chua len lai
            time.sleep(2)
            continue
        time.sleep(1)
    raise AssertionError("agent-api khong khoe lai sau khi restart")


def traces(session_id: str, attempts: int = 15) -> list[dict[str, Any]]:
    """Trace theo sessionId = "<sub>:<thread_id>"; Langfuse ghi bat dong bo nen phai doi."""
    bien = env()
    key = base64.b64encode(
        f"{bien['LANGFUSE_PUBLIC_KEY']}:{bien['LANGFUSE_SECRET_KEY']}".encode()
    ).decode()
    for _ in range(attempts):
        data = request(
            LANGFUSE + "/api/public/traces?" + urlencode({"sessionId": session_id}),
            authorization="Basic " + key,
        )
        found = [t for t in data["data"] if t.get("sessionId") == session_id]
        if found:
            return found
        time.sleep(2)
    return []


def agent_logs(tail: int = 400) -> str:
    out = subprocess.run(
        [*COMPOSE_FULL, "logs", "--tail", str(tail), "agent-api"],
        check=True,
        capture_output=True,
        encoding="utf-8",
        timeout=60,
    )
    return out.stdout + out.stderr


def numbers_in(text: str) -> set[int]:
    """Moi so trong cau tra loi, da bo dau phan cach nghin."""
    plain = re.sub("(?<=\\d)[,.\u00a0 ](?=\\d)", "", text)
    return {int(match) for match in re.findall(r"\d+", plain)}
