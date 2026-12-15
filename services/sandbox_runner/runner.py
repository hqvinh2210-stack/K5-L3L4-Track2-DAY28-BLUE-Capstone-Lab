"""Chay ma Python la trong container tam duoc cung hoa.

Nguyen tac (docs/API-SPEC.md muc sandbox-runner):
- Nguoi goi CHI truyen `code`. Khong chon duoc image, mount, mang, user hay runtime.
- Container khong mang, FS goc chi doc, bo het capability, user 65534, gioi han
  pids/RAM/CPU, tmpfs /tmp khong exec, timeout ~10 giay.
- Luon xoa container sau khi chay, ke ca khi loi hay qua han.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Final, Protocol

from shared.contracts.sandbox import STDERR_LIMIT, STDOUT_LIMIT, RunResult

TIMEOUT_EXIT_CODE: Final[int] = 137

DEFAULT_IMAGE: Final[str] = "python:3.11-slim"
DEFAULT_TIMEOUT_SECONDS: Final[float] = 10.0
DEFAULT_MEM_LIMIT: Final[str] = "256m"
DEFAULT_PIDS_LIMIT: Final[int] = 64
DEFAULT_NANO_CPUS: Final[int] = 500_000_000  # 0.5 CPU
SANDBOX_USER: Final[str] = "65534"


@dataclass(frozen=True, slots=True)
class SandboxSettings:
    """Cau hinh do VAN HANH quyet dinh, khong phai nguoi goi."""

    image: str = DEFAULT_IMAGE
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    mem_limit: str = DEFAULT_MEM_LIMIT
    pids_limit: int = DEFAULT_PIDS_LIMIT
    nano_cpus: int = DEFAULT_NANO_CPUS
    runtime: str | None = None
    """None = de Docker chon mac dinh (runc). Dat `runsc` khi host co gVisor."""

    @classmethod
    def from_env(cls) -> SandboxSettings:
        runtime = os.environ.get("SANDBOX_RUNTIME") or None
        return cls(
            image=os.environ.get("SANDBOX_IMAGE", DEFAULT_IMAGE),
            timeout_seconds=float(
                os.environ.get("SANDBOX_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS)
            ),
            mem_limit=os.environ.get("SANDBOX_MEM_LIMIT", DEFAULT_MEM_LIMIT),
            pids_limit=int(os.environ.get("SANDBOX_PIDS_LIMIT", DEFAULT_PIDS_LIMIT)),
            nano_cpus=int(os.environ.get("SANDBOX_NANO_CPUS", DEFAULT_NANO_CPUS)),
            runtime=runtime,
        )


class ContainerLike(Protocol):
    attrs: dict[str, Any]

    def start(self) -> None: ...
    def wait(self, *, timeout: float | None = ...) -> dict[str, Any]: ...
    def logs(self, *, stdout: bool = ..., stderr: bool = ...) -> bytes: ...
    def kill(self) -> None: ...
    def reload(self) -> None: ...
    def remove(self, *, force: bool = ...) -> None: ...


class ContainersLike(Protocol):
    def create(self, **kwargs: Any) -> ContainerLike: ...


class DockerLike(Protocol):
    @property
    def containers(self) -> ContainersLike: ...

    def version(self) -> dict[str, Any]: ...


def _truncate(raw: bytes, limit: int) -> str:
    text = raw.decode("utf-8", errors="replace")
    return text if len(text) <= limit else text[:limit]


class SandboxRunner:
    """Moi lan goi `run` la mot container moi, bi xoa ngay sau do."""

    def __init__(self, client: DockerLike, settings: SandboxSettings | None = None) -> None:
        self._client = client
        self._settings = settings or SandboxSettings()

    @property
    def settings(self) -> SandboxSettings:
        return self._settings

    def container_kwargs(self, code: str) -> dict[str, Any]:
        """Tham so tao container. Tach rieng de test khang dinh tung co cung hoa."""
        settings = self._settings
        kwargs: dict[str, Any] = {
            "image": settings.image,
            "command": ["python", "-I", "-c", code],
            "network_mode": "none",
            "read_only": True,
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges"],
            "user": SANDBOX_USER,
            "pids_limit": settings.pids_limit,
            "mem_limit": settings.mem_limit,
            "memswap_limit": settings.mem_limit,
            "nano_cpus": settings.nano_cpus,
            "tmpfs": {"/tmp": "rw,noexec,nosuid,nodev,size=16m"},
            "environment": {"HOME": "/tmp", "PYTHONDONTWRITEBYTECODE": "1"},
            "working_dir": "/tmp",
            "detach": True,
            "auto_remove": False,
            "stdin_open": False,
            "tty": False,
        }
        if settings.runtime:
            kwargs["runtime"] = settings.runtime
        return kwargs

    def probe(self) -> tuple[str, str]:
        """(kernel, runtime) that cua host, dung cho GET /probe va bao cao muc 2."""
        version = self._client.version()
        kernel = str(version.get("KernelVersion", "unknown"))
        return kernel, self._settings.runtime or "runc"

    def run(self, code: str) -> RunResult:
        started = time.monotonic()
        container = self._client.containers.create(**self.container_kwargs(code))
        timed_out = False
        exit_code = TIMEOUT_EXIT_CODE
        oom_killed = False
        runtime = self._settings.runtime or "runc"
        try:
            container.start()
            try:
                ket_qua = container.wait(timeout=self._settings.timeout_seconds)
                exit_code = int(ket_qua.get("StatusCode", TIMEOUT_EXIT_CODE))
            except Exception:
                # Qua han: giet container, bao dung ma 137 va co timed_out.
                timed_out = True
                exit_code = TIMEOUT_EXIT_CODE
                container.kill()
            stdout = _truncate(container.logs(stdout=True, stderr=False), STDOUT_LIMIT)
            stderr = _truncate(container.logs(stdout=False, stderr=True), STDERR_LIMIT)
            container.reload()
            state = container.attrs.get("State", {})
            oom_killed = bool(state.get("OOMKilled", False))
            # Runtime THAT doc tu container, khong suy tu bien moi truong.
            runtime = str(container.attrs.get("HostConfig", {}).get("Runtime") or runtime)
        finally:
            # Luon xoa, ke ca khi da nem loi o tren.
            container.remove(force=True)

        return RunResult(
            exit_code=exit_code,
            timed_out=timed_out,
            stdout=stdout,
            stderr=stderr,
            oom_killed=oom_killed,
            runtime=runtime,
            seconds=round(time.monotonic() - started, 3),
        )
