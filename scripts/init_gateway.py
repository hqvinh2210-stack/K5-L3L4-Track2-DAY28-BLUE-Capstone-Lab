"""Tao virtual key cua LiteLLM cho tung service. Idempotent, A goi tu `make up`.

Quy tac:
- Chay lai khong tao trung: key da ton tai va con song -> bo qua, thoat ma 0.
- Khoa ghi ra .work/litellm-keys.env (chmod 600, da gitignore), KHONG in ra stdout/log.
- Moi service mot key rieng co ngan sach, de chi phi tach bach va chan chay ngan sach.
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import Final

KEY_FILE: Final[pathlib.Path] = pathlib.Path(".work/litellm-keys.env")

BUDGETS: Final[dict[str, float]] = {
    "agent-api": 1.0,
    "research-agent": 0.5,
}

ENV_NAMES: Final[dict[str, str]] = {
    "agent-api": "LITELLM_KEY_AGENT_API",
    "research-agent": "LITELLM_KEY_RESEARCH_AGENT",
}

HttpCall = Callable[[str, str, Mapping[str, object] | None, str], dict[str, object]]


def _http(
    method: str, url: str, body: Mapping[str, object] | None, master_key: str
) -> dict[str, object]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {master_key}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = response.read().decode("utf-8")
    parsed = json.loads(payload) if payload else {}
    return parsed if isinstance(parsed, dict) else {"result": parsed}


def parse_key_file(text: str) -> dict[str, str]:
    """Doc file khoa dang KEY=value, bo qua dong trong va dong chu thich."""
    keys: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, _, value = stripped.partition("=")
        if value.strip():
            keys[name.strip()] = value.strip()
    return keys


def format_key_file(keys: Mapping[str, str]) -> str:
    """Xuat file khoa, sap xep on dinh de chay lai khong tao diff vo nghia."""
    header = "# Sinh boi scripts/init_gateway.py. KHONG commit. chmod 600.\n"
    lines = [f"{name}={keys[name]}" for name in sorted(keys)]
    return header + "\n".join(lines) + "\n"


def key_is_alive(key: str, base_url: str, master_key: str, http: HttpCall) -> bool:
    """Key con dung duoc khong. Loi mang hay 401 deu coi la khong con dung duoc."""
    try:
        info = http("GET", f"{base_url}/key/info?key={key}", None, master_key)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError):
        return False
    return bool(info.get("info") or info.get("key"))


def generate_key(alias: str, base_url: str, master_key: str, http: HttpCall) -> str:
    """Tao virtual key moi cho `alias` voi ngan sach tuong ung."""
    body: dict[str, object] = {
        "key_alias": alias,
        "max_budget": BUDGETS[alias],
        "budget_duration": "30d",
        "models": ["llm", "embed"],
        "metadata": {"service": alias},
    }
    created = http("POST", f"{base_url}/key/generate", body, master_key)
    key = created.get("key")
    if not isinstance(key, str) or not key:
        raise RuntimeError(f"LiteLLM khong tra ve key cho alias {alias}")
    return key


def ensure_keys(
    base_url: str,
    master_key: str,
    http: HttpCall,
    key_file: pathlib.Path = KEY_FILE,
) -> dict[str, bool]:
    """Bao dam moi service co mot key con song. Tra {alias: vua_tao_moi}."""
    existing = parse_key_file(key_file.read_text(encoding="utf-8")) if key_file.exists() else {}
    keys = dict(existing)
    created: dict[str, bool] = {}

    for alias, env_name in ENV_NAMES.items():
        current = keys.get(env_name)
        if current and key_is_alive(current, base_url, master_key, http):
            created[alias] = False
            continue
        keys[env_name] = generate_key(alias, base_url, master_key, http)
        created[alias] = True

    if keys != existing:
        key_file.parent.mkdir(parents=True, exist_ok=True)
        key_file.write_text(format_key_file(keys), encoding="utf-8")
        key_file.chmod(0o600)
    return created


def main() -> int:
    base_url = os.environ.get("LITELLM_BASE_URL", "http://127.0.0.1:28108").rstrip("/")
    master_key = os.environ.get("LITELLM_MASTER_KEY", "")
    if not master_key:
        print("Thieu LITELLM_MASTER_KEY", file=sys.stderr)
        return 1

    try:
        created = ensure_keys(base_url, master_key, _http)
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, RuntimeError) as exc:
        print(f"Khong tao duoc virtual key: {exc}", file=sys.stderr)
        return 1

    for alias, is_new in sorted(created.items()):
        trang_thai = "da tao moi" if is_new else "da co san"
        # Chi in alias va ngan sach. TUYET DOI khong in gia tri key.
        print(f"virtual key {alias}: {trang_thai} (ngan sach {BUDGETS[alias]} USD)")
    print(f"Khoa luu tai {KEY_FILE} (chmod 600, khong commit)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
