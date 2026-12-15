import time

import jwt
import pytest
from starlette.testclient import TestClient

from services.mcp_data import tools

TOKEN = "mcp-test-only-not-a-deployed-secret"


def bearer(role: str, issuer: str = "vin-day28") -> dict[str, str]:
    signed = jwt.encode(
        {"sub": "test", "role": role, "iss": issuer, "exp": int(time.time()) + 60},
        TOKEN,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {signed}", "Accept": "application/json, text/event-stream"}


def test_direct_mcp_erp_requires_analyst(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", TOKEN)
    calls = []

    def fake_read(*args: object) -> list[dict[str, object]]:
        calls.append(args)
        return [{"id": "O-42", "status": "confirmed"}]

    monkeypatch.setattr(tools, "read_table", fake_read)
    envelope = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "read_erp", "arguments": {}},
    }

    with TestClient(tools.app) as client:
        assert client.post("/mcp", json=envelope).status_code == 401
        assert (
            client.post("/mcp", json=envelope, headers=bearer("analyst", "wrong")).status_code
            == 401
        )
        denied = client.post("/mcp", json=envelope, headers=bearer("viewer")).json()
        assert denied["result"]["isError"]
        assert not calls
        allowed = client.post("/mcp", json=envelope, headers=bearer("analyst")).json()
        assert not allowed["result"]["isError"]
        assert len(calls) == 1
