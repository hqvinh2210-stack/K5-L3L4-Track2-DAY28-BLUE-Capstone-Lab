"""Spec 05: tung co cung hoa, timeout, dọn container, cat log."""

from __future__ import annotations

import pytest

from services.sandbox_runner.runner import (
    SANDBOX_USER,
    TIMEOUT_EXIT_CODE,
    SandboxRunner,
    SandboxSettings,
)
from shared.contracts.sandbox import STDERR_LIMIT, STDOUT_LIMIT
from tests.unit.sandbox_runner.conftest import FakeContainer, FakeDocker


def test_container_duoc_cung_hoa_du_moi_co(runner: SandboxRunner) -> None:
    runner.run("print(1)")
    kwargs = runner._client.containers.kwargs  # type: ignore[attr-defined]

    assert kwargs["command"] == ["python", "-I", "-c", "print(1)"]
    assert kwargs["network_mode"] == "none"
    assert kwargs["read_only"] is True
    assert kwargs["cap_drop"] == ["ALL"]
    assert kwargs["security_opt"] == ["no-new-privileges"]
    assert kwargs["user"] == SANDBOX_USER
    assert kwargs["pids_limit"] > 0
    assert kwargs["mem_limit"] == kwargs["memswap_limit"]
    assert kwargs["nano_cpus"] > 0
    assert "noexec" in kwargs["tmpfs"]["/tmp"]
    assert kwargs["auto_remove"] is False


def test_nguoi_goi_khong_chon_duoc_image_mount_mang(runner: SandboxRunner) -> None:
    """Chu ky `run` chi nhan `code`: khong co duong truyen image/mount/network."""
    import inspect

    assert set(inspect.signature(runner.run).parameters) == {"code"}
    kwargs = runner.container_kwargs("print(1)")
    assert "volumes" not in kwargs and "mounts" not in kwargs
    assert kwargs["image"] == SandboxSettings().image


def test_chay_thanh_cong_tra_stdout(fake_docker: FakeDocker) -> None:
    fake_docker.containers.container = FakeContainer(exit_code=0, stdout=b"5050\n")
    ket_qua = SandboxRunner(fake_docker).run("print(sum(range(1, 101)))")

    assert ket_qua.exit_code == 0
    assert ket_qua.stdout == "5050\n"
    assert ket_qua.timed_out is False
    assert ket_qua.seconds >= 0


def test_loi_cua_nguoi_dung_duoc_bao_that(fake_docker: FakeDocker) -> None:
    loi = b"urllib.error.URLError: <urlopen error [Errno -3] Temporary failure>"
    fake_docker.containers.container = FakeContainer(exit_code=1, stderr=loi)
    ket_qua = SandboxRunner(fake_docker).run("import urllib.request")

    assert ket_qua.exit_code == 1
    assert "URLError" in ket_qua.stderr


def test_qua_han_thi_giet_va_bao_137(fake_docker: FakeDocker) -> None:
    container = FakeContainer(treo=True)
    fake_docker.containers.container = container
    ket_qua = SandboxRunner(fake_docker, SandboxSettings(timeout_seconds=0.1)).run(
        "while True: pass"
    )

    assert ket_qua.timed_out is True
    assert ket_qua.exit_code == TIMEOUT_EXIT_CODE
    assert container.killed is True
    assert container.removed is True


def test_oom_duoc_bao_cao(fake_docker: FakeDocker) -> None:
    fake_docker.containers.container = FakeContainer(exit_code=137, oom=True)
    assert SandboxRunner(fake_docker).run("x = bytearray(10**9)").oom_killed is True


def test_luon_xoa_container_ke_ca_khi_loi(fake_docker: FakeDocker) -> None:
    container = FakeContainer()

    def start_loi() -> None:
        raise RuntimeError("docker hong")

    container.start = start_loi  # type: ignore[method-assign]
    fake_docker.containers.container = container

    with pytest.raises(RuntimeError, match="docker hong"):
        SandboxRunner(fake_docker).run("print(1)")
    assert container.removed is True


def test_cat_log_dai(fake_docker: FakeDocker) -> None:
    fake_docker.containers.container = FakeContainer(
        stdout=b"a" * (STDOUT_LIMIT + 500), stderr=b"b" * (STDERR_LIMIT + 500)
    )
    ket_qua = SandboxRunner(fake_docker).run("print('a' * 99999)")

    assert len(ket_qua.stdout) == STDOUT_LIMIT
    assert len(ket_qua.stderr) == STDERR_LIMIT


def test_runtime_doc_that_tu_container(fake_docker: FakeDocker) -> None:
    fake_docker.containers.container = FakeContainer(runtime="runsc")
    # Cau hinh noi runc nhung container bao runsc -> phai tin container.
    ket_qua = SandboxRunner(fake_docker, SandboxSettings(runtime=None)).run("print(1)")
    assert ket_qua.runtime == "runsc"


def test_runtime_runsc_duoc_truyen_khi_host_ho_tro(fake_docker: FakeDocker) -> None:
    runner = SandboxRunner(fake_docker, SandboxSettings(runtime="runsc"))
    assert runner.container_kwargs("print(1)")["runtime"] == "runsc"
    assert "runtime" not in SandboxRunner(fake_docker).container_kwargs("print(1)")


def test_probe_tra_kernel_va_runtime(fake_docker: FakeDocker) -> None:
    kernel, runtime = SandboxRunner(fake_docker).probe()
    assert kernel == "7.0.0-48-generic"
    assert runtime == "runc"


def test_moi_lan_chay_la_container_moi(runner: SandboxRunner) -> None:
    runner.run("print(1)")
    runner.run("print(2)")
    assert runner._client.containers.so_lan_tao == 2  # type: ignore[attr-defined]
