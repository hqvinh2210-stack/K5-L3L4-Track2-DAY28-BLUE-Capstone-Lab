import base64
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OPTIONAL = {
    "LLM_API_KEY",
    "LLM_MODEL",
    "PIPELINE_LITELLM_KEY",
    "KNOWLEDGE_LITELLM_KEY",
    "LANGFUSE_HOST",
}
# Langfuse doi khoa ma hoa dai dung 256 bit dang hex.
HEX64 = {"LANGFUSE_ENCRYPTION_KEY"}
KEY_PREFIX = {"LANGFUSE_PUBLIC_KEY": "pk-lf-", "LANGFUSE_SECRET_KEY": "sk-lf-"}


def read_env(path: Path) -> dict[str, str]:
    return (
        {
            line.split("=", 1)[0]: line.split("=", 1)[1].strip()
            for line in path.read_text(encoding="utf-8").splitlines()
            if "=" in line and not line.lstrip().startswith("#")
        }
        if path.exists()
        else {}
    )


def initialize() -> dict[str, str]:
    target = ROOT / ".env"
    existing = read_env(target)
    generated = {}
    for key, default in read_env(ROOT / ".env.example").items():
        if key not in existing:
            generated[key] = (
                default
                if key in OPTIONAL
                else base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
                if key == "AIRFLOW_FERNET_KEY"
                else secrets.token_hex(32)
                if key in HEX64
                else KEY_PREFIX.get(key, "") + secrets.token_hex(24)
            )
    if generated:
        fd = os.open(target, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as file:
            if target.stat().st_size:
                file.write("\n")
            file.writelines(f"{key}={value}\n" for key, value in generated.items())
        if os.name != "nt":
            target.chmod(0o600)
    return existing | generated


if __name__ == "__main__":
    initialize()
