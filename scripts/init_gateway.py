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
DOTENV_FILE: Final[pathlib.Path] = pathlib.Path(".env")

BUDGETS: Final[dict[str, float]] = {
    "agent-api": 1.0,
    "research-agent": 0.5,
    # Hai khoa duoi day phuc vu service cua role A, chi dung alias `embed` (chi phi 0).
    "pipeline": 0.2,
    "mcp-knowledge": 0.2,
}

MODELS: Final[dict[str, list[str]]] = {
    "agent-api": ["llm", "embed"],
    "research-agent": ["llm", "embed"],
    "pipeline": ["embed"],
    "mcp-knowledge": ["embed"],
}

ENV_NAMES: Final[dict[str, str]] = {
    "agent-api": "LITELLM_KEY_AGENT_API",
    "research-agent": "LITELLM_KEY_RESEARCH_AGENT",
    "pipeline": "PIPELINE_LITELLM_KEY",
    "mcp-knowledge": "KNOWLEDGE_LITELLM_KEY",
}

DOTENV_ALIASES: Final[frozenset[str]] = frozenset({"pipeline", "mcp-knowledge"})
"""Service cua A doc khoa qua noi suy ${...} nen khoa phai nam trong .env, khong phai .work."""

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


def key_is_alive(key: str, base_url: str, http: HttpCall) -> bool:
    """Kiểm tra gateway nhận khóa mà không ghi khóa vào URL hay gọi mô hình."""
    try:
        info = http("GET", f"{base_url}/v1/models", None, key)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403, 404):
            return False
        raise
    return bool(info.get("data"))


def generate_key(alias: str, base_url: str, master_key: str, http: HttpCall) -> str:
    """Tao virtual key moi cho `alias` voi ngan sach tuong ung."""
    body: dict[str, object] = {
        "key_alias": alias,
        "max_budget": BUDGETS[alias],
        "budget_duration": "30d",
        "models": MODELS[alias],
        "metadata": {"service": alias},
    }
    if alias == "agent-api":
        body["object_permission"] = {"mcp_access_groups": ["lab-agent"]}
    created = http("POST", f"{base_url}/key/generate", body, master_key)
    key = created.get("key")
    if not isinstance(key, str) or not key:
        raise RuntimeError(f"LiteLLM khong tra ve key cho alias {alias}")
    return key


def update_dotenv(
    path: pathlib.Path, values: Mapping[str, str], *, replace_invalid: bool = False
) -> None:
    """Dien gia tri vao .env ma GIU NGUYEN moi dong khac.

    Giữ giá trị hiện tại trừ khi caller đã xác minh khóa hết hiệu lực.
    """
    if not values:
        return
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    con_lai = dict(values)
    ra: list[str] = []
    for line in lines:
        name = line.split("=", 1)[0].strip() if "=" in line else ""
        if name in con_lai and (replace_invalid or not line.split("=", 1)[1].strip()):
            ra.append(f"{name}={con_lai.pop(name)}")
        else:
            con_lai.pop(name, None) if name in con_lai else None
            ra.append(line)
    ra.extend(f"{name}={value}" for name, value in sorted(con_lai.items()))
    path.write_text("\n".join(ra) + "\n", encoding="utf-8")
    path.chmod(0o600)


def ensure_keys(
    base_url: str,
    master_key: str,
    http: HttpCall,
    key_file: pathlib.Path | None = None,
    dotenv_file: pathlib.Path | None = None,
) -> dict[str, bool]:
    """Bao dam moi service co mot key con song. Tra {alias: vua_tao_moi}."""
    key_file = key_file if key_file is not None else KEY_FILE
    dotenv_file = dotenv_file if dotenv_file is not None else DOTENV_FILE
    existing = parse_key_file(key_file.read_text(encoding="utf-8")) if key_file.exists() else {}
    tu_dotenv = (
        parse_key_file(dotenv_file.read_text(encoding="utf-8")) if dotenv_file.exists() else {}
    )
    keys = dict(existing)
    created: dict[str, bool] = {}
    them_vao_dotenv: dict[str, str] = {}

    for alias, env_name in ENV_NAMES.items():
        trong_dotenv = alias in DOTENV_ALIASES
        current = tu_dotenv.get(env_name) if trong_dotenv else keys.get(env_name)
        if current and key_is_alive(current, base_url, http):
            created[alias] = False
            continue
        key = generate_key(alias, base_url, master_key, http)
        created[alias] = True
        if trong_dotenv:
            them_vao_dotenv[env_name] = key
        else:
            keys[env_name] = key

    if keys != existing:
        key_file.parent.mkdir(parents=True, exist_ok=True)
        key_file.write_text(format_key_file(keys), encoding="utf-8")
        key_file.chmod(0o600)
    update_dotenv(dotenv_file, them_vao_dotenv, replace_invalid=True)
    return created


def main() -> int:
    base_url = os.environ.get("LITELLM_BASE_URL", "http://127.0.0.1:28108").rstrip("/")
    dotenv = (
        parse_key_file(DOTENV_FILE.read_text(encoding="utf-8")) if DOTENV_FILE.is_file() else {}
    )
    master_key = os.environ.get("LITELLM_MASTER_KEY") or dotenv.get("LITELLM_MASTER_KEY", "")
    if not master_key:
        print("Thieu LITELLM_MASTER_KEY", file=sys.stderr)
        return 1

    try:
        created = ensure_keys(base_url, master_key, _http, KEY_FILE, DOTENV_FILE)
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, RuntimeError) as exc:
        print(f"Khong tao duoc virtual key: {exc}", file=sys.stderr)
        return 1

    for alias, is_new in sorted(created.items()):
        trang_thai = "da tao moi" if is_new else "da co san"
        # Chi in alias va ngan sach. TUYET DOI khong in gia tri key.
        print(f"virtual key {alias}: {trang_thai} (ngan sach {BUDGETS[alias]} USD)")
    print(f"Virtual key lưu tại {KEY_FILE}, đường dẫn đã được Git bỏ qua.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
