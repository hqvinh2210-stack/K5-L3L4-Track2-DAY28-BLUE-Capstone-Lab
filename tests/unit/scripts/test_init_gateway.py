"""Spec 02: init_gateway phai idempotent, khong lo khoa, ngan sach dung."""

import json
import os
import pathlib
from collections.abc import Mapping

import pytest

from scripts import init_gateway


class FakeLiteLLM:
    """Gia lap LiteLLM: dem so lan tao key va biet key nao con song."""

    def __init__(self, alive: set[str] | None = None) -> None:
        self.alive = alive or set()
        self.generated: list[str] = []
        self.counter = 0

    def __call__(
        self, method: str, url: str, body: Mapping[str, object] | None, master_key: str
    ) -> dict[str, object]:
        if method == "GET" and url.endswith("/v1/models"):
            if master_key in self.alive:
                return {"data": [{"id": "embed"}]}
            return {}
        if method == "POST" and url.endswith("/key/generate"):
            assert master_key == "master"
            assert body is not None
            alias = str(body["key_alias"])
            assert body["max_budget"] == init_gateway.BUDGETS[alias]
            self.counter += 1
            self.generated.append(alias)
            return {"key": f"sk-fake-{alias}-{self.counter}"}
        raise AssertionError(f"Loi goi khong mong doi: {method} {url}")


def test_tao_du_khoa_cho_ca_hai_vai_khi_chay_lan_dau(tmp_path: pathlib.Path) -> None:
    http = FakeLiteLLM()
    key_file = tmp_path / "litellm-keys.env"
    dotenv = tmp_path / ".env"
    dotenv.write_text("PIPELINE_LITELLM_KEY=\nKNOWLEDGE_LITELLM_KEY=\n", encoding="utf-8")

    created = init_gateway.ensure_keys("http://x", "master", http, key_file, dotenv)

    assert created == {
        "agent-api": True,
        "research-agent": True,
        "pipeline": True,
        "mcp-knowledge": True,
    }
    assert sorted(http.generated) == ["agent-api", "mcp-knowledge", "pipeline", "research-agent"]
    # Khoa cua B nam trong .work, khoa cua A nam trong .env (A doc bang noi suy ${...}).
    cua_b = init_gateway.parse_key_file(key_file.read_text(encoding="utf-8"))
    assert set(cua_b) == {"LITELLM_KEY_AGENT_API", "LITELLM_KEY_RESEARCH_AGENT"}
    cua_a = init_gateway.parse_key_file(dotenv.read_text(encoding="utf-8"))
    assert set(cua_a) == {"PIPELINE_LITELLM_KEY", "KNOWLEDGE_LITELLM_KEY"}


def test_chay_lai_khong_tao_trung(tmp_path: pathlib.Path) -> None:
    key_file = tmp_path / "litellm-keys.env"
    dotenv = tmp_path / ".env"
    dotenv.write_text("PIPELINE_LITELLM_KEY=\nKNOWLEDGE_LITELLM_KEY=\n", encoding="utf-8")
    first = FakeLiteLLM()
    init_gateway.ensure_keys("http://x", "master", first, key_file, dotenv)

    keys = init_gateway.parse_key_file(key_file.read_text(encoding="utf-8"))
    keys |= init_gateway.parse_key_file(dotenv.read_text(encoding="utf-8"))
    second = FakeLiteLLM(alive=set(keys.values()))
    created = init_gateway.ensure_keys("http://x", "master", second, key_file, dotenv)

    assert set(created.values()) == {False}
    assert second.generated == []


def test_key_chet_thi_cap_lai(tmp_path: pathlib.Path) -> None:
    key_file = tmp_path / "litellm-keys.env"
    dotenv = tmp_path / ".env"
    init_gateway.ensure_keys("http://x", "master", FakeLiteLLM(), key_file, dotenv)
    keys = init_gateway.parse_key_file(key_file.read_text(encoding="utf-8"))
    chi_con_mot = {keys["LITELLM_KEY_AGENT_API"]}

    created = init_gateway.ensure_keys(
        "http://x", "master", FakeLiteLLM(alive=chi_con_mot), key_file, dotenv
    )

    assert created["agent-api"] is False
    assert created["research-agent"] is True
    moi = init_gateway.parse_key_file(key_file.read_text(encoding="utf-8"))
    assert moi["LITELLM_KEY_AGENT_API"] == keys["LITELLM_KEY_AGENT_API"]
    assert moi["LITELLM_KEY_RESEARCH_AGENT"] != keys["LITELLM_KEY_RESEARCH_AGENT"]


@pytest.mark.skipif(os.name == "nt", reason="Windows dùng ACL NTFS thay cho bit quyền POSIX")
def test_file_khoa_chi_chu_so_huu_doc_duoc(tmp_path: pathlib.Path) -> None:
    key_file = tmp_path / "litellm-keys.env"
    dotenv = tmp_path / ".env"
    init_gateway.ensure_keys("http://x", "master", FakeLiteLLM(), key_file, dotenv)
    assert key_file.stat().st_mode & 0o777 == 0o600
    assert dotenv.stat().st_mode & 0o777 == 0o600


def test_khong_in_gia_tri_key_ra_stdout(
    tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    key_file = tmp_path / "litellm-keys.env"
    monkeypatch.setattr(init_gateway, "KEY_FILE", key_file)
    monkeypatch.setattr(init_gateway, "DOTENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(init_gateway, "_http", FakeLiteLLM())
    monkeypatch.setenv("LITELLM_MASTER_KEY", "master")
    monkeypatch.setenv("LITELLM_BASE_URL", "http://x")

    assert init_gateway.main() == 0

    ra = capsys.readouterr().out
    assert "sk-fake" not in ra
    assert "master" not in ra
    assert "agent-api" in ra and "research-agent" in ra


def test_thieu_master_key_thi_that_bai(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
) -> None:
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
    monkeypatch.setattr(init_gateway, "DOTENV_FILE", tmp_path / ".env")
    assert init_gateway.main() == 1
    assert "LITELLM_MASTER_KEY" in capsys.readouterr().err


def test_parse_va_format_di_qua_lai_duoc() -> None:
    goc = {"A": "1", "B": "2"}
    assert init_gateway.parse_key_file(init_gateway.format_key_file(goc)) == goc
    assert init_gateway.parse_key_file("# chu thich\n\nX=\nY=9\n") == {"Y": "9"}


def test_ngan_sach_dung_dac_ta() -> None:
    assert init_gateway.BUDGETS["agent-api"] == 1.0
    assert init_gateway.BUDGETS["research-agent"] == 0.5
    # Khoa cua role A chi dung alias embed (chi phi 0).
    assert init_gateway.MODELS["pipeline"] == ["embed"]
    assert init_gateway.MODELS["mcp-knowledge"] == ["embed"]


def test_update_dotenv_giu_nguyen_dong_khac_va_khong_dap_khoa_da_co(
    tmp_path: pathlib.Path,
) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "# chu thich\nJWT_SECRET=giu-nguyen\nPIPELINE_LITELLM_KEY=\n"
        "KNOWLEDGE_LITELLM_KEY=da-co-san\n",
        encoding="utf-8",
    )

    init_gateway.update_dotenv(
        dotenv, {"PIPELINE_LITELLM_KEY": "moi", "KNOWLEDGE_LITELLM_KEY": "khong-duoc-dap"}
    )

    ket_qua = dotenv.read_text(encoding="utf-8")
    assert "# chu thich" in ket_qua
    assert "JWT_SECRET=giu-nguyen" in ket_qua
    assert "PIPELINE_LITELLM_KEY=moi" in ket_qua
    assert "KNOWLEDGE_LITELLM_KEY=da-co-san" in ket_qua


def test_alias_llm_va_embed_khong_ghi_cung_trong_config() -> None:
    config = pathlib.Path("infra/litellm/config.yaml").read_text(encoding="utf-8")
    assert "os.environ/LLM_MODEL" in config
    assert "os.environ/LLM_API_KEY" in config
    assert "output_vector_size: 384" in config
    assert "sk-or-" not in config
    assert "claude-" not in config and "gpt-" not in config


def test_config_khai_bao_du_ba_mcp_server() -> None:
    config = pathlib.Path("infra/litellm/config.yaml").read_text(encoding="utf-8")
    for server in ("mcp-data", "mcp-knowledge", "mcp-actions"):
        assert server in config


def test_fixture_khong_lan_vao_ma_nguon() -> None:
    # Canh bao som neu ai do chep key that vao repo.
    for path in pathlib.Path("infra").rglob("*.yaml"):
        assert "sk-or-" not in path.read_text(encoding="utf-8")
    assert json.dumps({"ok": True})
