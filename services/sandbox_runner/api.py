"""sandbox-runner: API noi bo, chi agent-api goi duoc."""

from __future__ import annotations

import os
import secrets
from typing import Annotated, Any

import docker
from fastapi import Depends, FastAPI, Header, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, generate_latest

from services.sandbox_runner.runner import SandboxRunner, SandboxSettings
from shared.contracts.sandbox import Probe, RunRequest, RunResult

REGISTRY = CollectorRegistry(auto_describe=True)
SANDBOX_RUNS = Counter(
    "day28_sandbox_runs_total",
    "So lan chay sandbox theo ket qua",
    labelnames=("outcome",),
    registry=REGISTRY,
)


def _token() -> str:
    token = os.environ.get("SANDBOX_TOKEN")
    if not token:
        raise RuntimeError("Thieu SANDBOX_TOKEN")
    return token


def verify_bearer(authorization: Annotated[str | None, Header()] = None) -> None:
    """So sanh HANG THOI GIAN de khong lo do dai/noi dung token qua thoi gian phan hoi."""
    expected = _token()
    prefix = "bearer "
    if not authorization or not authorization.lower().startswith(prefix):
        raise HTTPException(status_code=401, detail="Thieu bearer token")
    if not secrets.compare_digest(authorization[len(prefix) :].strip(), expected):
        raise HTTPException(status_code=401, detail="Token khong dung")


def outcome_of(result: RunResult) -> str:
    if result.timed_out:
        return "timeout"
    return "ok" if result.exit_code == 0 else "error"


def create_app(runner: SandboxRunner | None = None) -> FastAPI:
    app = FastAPI(title="sandbox-runner", version="1.0.0")
    app.state.runner = runner

    def get_runner() -> SandboxRunner:
        if app.state.runner is None:
            client: Any = docker.from_env()
            app.state.runner = SandboxRunner(client, SandboxSettings.from_env())
        runner_now: SandboxRunner = app.state.runner
        return runner_now

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics")
    def metrics() -> Response:
        return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)

    @app.get("/probe", dependencies=[Depends(verify_bearer)])
    def probe() -> Probe:
        kernel, runtime = get_runner().probe()
        return Probe(kernel=kernel, runtime=runtime)

    @app.post("/run", dependencies=[Depends(verify_bearer)])
    def run(request: RunRequest) -> RunResult:
        result = get_runner().run(request.code)
        SANDBOX_RUNS.labels(outcome=outcome_of(result)).inc()
        return result

    return app
