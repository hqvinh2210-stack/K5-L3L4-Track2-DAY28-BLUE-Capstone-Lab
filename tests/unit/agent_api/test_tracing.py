"""Trace la bat buoc nhung khong duoc lam hong duong chay chinh."""

from __future__ import annotations

from services.agent_api import tracing
from shared.contracts.identity import Claims

CLAIMS = Claims(sub="an.nguyen", role="analyst", iat=0, exp=0, iss="vin-day28")


def test_thieu_khoa_thi_coi_nhu_tat() -> None:
    assert tracing.tracing_enabled({}) is False
    assert tracing.tracing_enabled({"LANGFUSE_PUBLIC_KEY": "pk"}) is False
    assert (
        tracing.tracing_enabled({"LANGFUSE_PUBLIC_KEY": " ", "LANGFUSE_SECRET_KEY": "sk"}) is False
    )
    assert (
        tracing.tracing_enabled({"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk"}) is True
    )


def test_chua_cau_hinh_thi_khong_co_callback_va_khong_no() -> None:
    assert tracing.build_callbacks({}) == []
    config = tracing.run_config(CLAIMS, "thread-abc", "chat", {})
    # Van phai co thread_id, neu khong thi mat bo nho hoi thoai.
    assert config["configurable"] == {"thread_id": "thread-abc"}
    assert config["run_name"] == "agent-chat"
    assert "callbacks" not in config


def test_co_khoa_thi_gan_callback_va_nhan_dien_phien() -> None:
    env = {"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk"}
    config = tracing.run_config(CLAIMS, "thread-abc", "chat", env)

    assert len(config["callbacks"]) == 1
    # sessionId ma bo test cua ca hai vai tra cuu: "<sub>:<thread_id>".
    assert config["run_name"] == "agent-chat"
    assert config["configurable"]["thread_id"] == "thread-abc"
    assert config["metadata"]["langfuse_user_id"] == "an.nguyen"
    assert config["metadata"]["langfuse_session_id"] == "thread-abc"
    assert "role:analyst" in config["metadata"]["langfuse_tags"]


def test_metadata_khong_lo_id_hoi_thoai_tho() -> None:
    meta = tracing.trace_metadata(CLAIMS, "thread-abc", "resume")
    assert meta["langfuse_session_id"] == "thread-abc"
    assert "kind:resume" in meta["langfuse_tags"]


def test_flush_khong_nem_loi_khi_chua_cau_hinh() -> None:
    tracing.flush({})
