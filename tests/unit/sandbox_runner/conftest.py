"""Docker gia: khang dinh tham so cung hoa ma khong can Docker that."""

from __future__ import annotations

from typing import Any

import pytest

from services.sandbox_runner.runner import SandboxRunner, SandboxSettings


class FakeContainer:
    def __init__(
        self,
        *,
        exit_code: int = 0,
        stdout: bytes = b"",
        stderr: bytes = b"",
        treo: bool = False,
        oom: bool = False,
        runtime: str = "runc",
    ) -> None:
        self.attrs: dict[str, Any] = {
            "State": {"OOMKilled": oom},
            "HostConfig": {"Runtime": runtime},
        }
        self._exit_code = exit_code
        self._stdout = stdout
        self._stderr = stderr
        self._treo = treo
        self.started = False
        self.killed = False
        self.removed = False

    def start(self) -> None:
        self.started = True

    def wait(self, *, timeout: float | None = None) -> dict[str, Any]:
        if self._treo:
            raise TimeoutError("qua han")
        return {"StatusCode": self._exit_code}

    def logs(self, *, stdout: bool = True, stderr: bool = True) -> bytes:
        return self._stdout if stdout else self._stderr

    def kill(self) -> None:
        self.killed = True

    def reload(self) -> None:
        pass

    def remove(self, *, force: bool = False) -> None:
        self.removed = True


class FakeContainers:
    def __init__(self, container: FakeContainer) -> None:
        self.container = container
        self.kwargs: dict[str, Any] = {}
        self.so_lan_tao = 0

    def create(self, **kwargs: Any) -> FakeContainer:
        self.kwargs = kwargs
        self.so_lan_tao += 1
        return self.container


class FakeDocker:
    def __init__(self, container: FakeContainer | None = None) -> None:
        self.containers = FakeContainers(container or FakeContainer())

    def version(self) -> dict[str, Any]:
        return {"KernelVersion": "7.0.0-48-generic"}


@pytest.fixture
def fake_docker() -> FakeDocker:
    return FakeDocker()


@pytest.fixture
def runner(fake_docker: FakeDocker) -> SandboxRunner:
    return SandboxRunner(fake_docker, SandboxSettings(timeout_seconds=1.0))
