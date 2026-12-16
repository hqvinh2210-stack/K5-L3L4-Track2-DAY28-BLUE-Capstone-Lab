import argparse
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError

from scripts import init_gateway
from scripts.init_env import ROOT, initialize, read_env
from scripts.verify import request
from scripts.wait_ready import wait_ready
from seed.generate import write_seed

FILES = (
    "compose.yaml",
    "compose.data.yaml",
    "compose.agents.yaml",
    "compose.metrics.yaml",
    "compose.tracing.yaml",
)
COMPOSE = ["docker", "compose", *(arg for path in FILES for arg in ("-f", path))]
COMPOSE_DATA = [
    "docker",
    "compose",
    "-f",
    "compose.yaml",
    "-f",
    "compose.data.yaml",
    "-f",
    "compose.metrics.yaml",
]
DATA_SERVICES = {
    "postgres",
    "minio",
    "qdrant",
    "kafka",
    "connect",
    "register-cdc",
    "pipeline",
    "airflow",
    "airflow-scheduler",
    "mcp-data",
    "mcp-knowledge",
    "prometheus",
    "grafana",
}
FULL_SERVICES = {
    "litellm",
    "agent-api",
    "mcp-actions",
    "sandbox-runner",
    "research-agent",
    "langfuse-web",
    "langfuse-worker",
    "clickhouse",
    "redis",
}


def run(*args: str) -> None:
    subprocess.run(args, check=True)


def compose_command(values: dict[str, str], *, a_only: bool = False) -> list[str]:
    base = COMPOSE_DATA if a_only else COMPOSE
    backend = values.get("DAY28_EMBEDDING_BACKEND", "vllm")
    if backend == "tei":
        return [*base, "-f", "compose.embedding-tei.yaml"]
    if backend == "vllm":
        return base.copy()
    raise SystemExit("DAY28_EMBEDDING_BACKEND must be vllm or tei.")


def embedding_snapshot_ready(config: dict[str, str]) -> bool:
    path = ROOT / "models" / "embed"
    weights = ["model.safetensors"]
    if config.get("DAY28_EMBEDDING_BACKEND") == "tei":
        weights.append("onnx/model.onnx")
    return (
        (path / "config.json").is_file()
        and (path / "tokenizer.json").is_file()
        and any((path / name).is_file() for name in weights)
    )


def ensure_sandbox_image(values: dict[str, str]) -> None:
    """The sandbox starts child containers from a local image via the Docker API."""
    image = values.get("SANDBOX_IMAGE") or "python:3.11-slim"
    local = subprocess.run(
        ["docker", "image", "inspect", "--", image],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
        timeout=60,
    )
    if local.returncode != 0:
        run("docker", "pull", "--", image)


def start_gateway(compose: list[str], values: dict[str, str]) -> None:
    provider = ROOT / ".llm.env"
    settings = read_env(provider)
    if not settings.get("LLM_API_KEY"):
        raise SystemExit("Set LLM_API_KEY in .llm.env before starting the full lab.")
    if not settings.get("LLM_MODEL"):
        default_model = values.get("LLM_MODEL")
        if not default_model:
            raise SystemExit("Set LLM_MODEL in .llm.env before starting the full lab.")
        init_gateway.update_dotenv(provider, {"LLM_MODEL": default_model})
    run(*compose, "up", "-d", "litellm")
    wait_ready(compose, {"litellm"})
    provisioned = init_gateway.ensure_keys(
        "http://127.0.0.1:28108", values["LITELLM_MASTER_KEY"], init_gateway._http
    )
    for service, created in provisioned.items():
        print(f"LiteLLM virtual key {service}: {'created' if created else 'reused'}", flush=True)


def wait_for_initial_data(compose: list[str], values: dict[str, str]) -> None:
    """A fresh project is ready for chat once Gold and the policy index are populated."""

    def missing() -> set[str]:
        pending = set()
        try:
            request("http://127.0.0.1:28116/publication", values["PIPELINE_TOKEN"])
        except HTTPError as error:
            if error.code != 404:
                raise
            pending.add("day28_cdc")
        try:
            docs = request(
                "http://127.0.0.1:28107/collections/docs",
                headers={"api-key": values["QDRANT_API_KEY"]},
            )["result"]
        except HTTPError as error:
            if error.code != 404:
                raise
            pending.add("day28_documents")
        else:
            if not docs["points_count"]:
                pending.add("day28_documents")
        return pending

    pending = missing()
    if not pending:
        return
    run_id = datetime.now(UTC).strftime("bootstrap-%Y%m%dT%H%M%S")
    deadline = time.monotonic() + 600
    triggered: set[str] = set()
    while pending and time.monotonic() < deadline:
        for dag in sorted(pending - triggered):
            trigger = subprocess.run(
                [
                    *compose,
                    "exec",
                    "-T",
                    "airflow",
                    "airflow",
                    "dags",
                    "trigger",
                    "--run-id",
                    run_id,
                    dag,
                ],
                capture_output=True,
                check=False,
                timeout=120,
                text=True,
            )
            if trigger.returncode == 0:
                print(f"Triggered initial Airflow DAG {dag}", flush=True)
                triggered.add(dag)
        pending = missing()
        if pending:
            time.sleep(5)
    if pending:
        raise TimeoutError("Initial Airflow DAGs did not publish: " + ", ".join(sorted(pending)))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("models", "up", "verify", "test", "stop", "status"))
    parser.add_argument("--a-only", choices=("0", "1"), default="0")
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.command == "models":
        if not embedding_snapshot_ready(read_env(ROOT / ".env") | os.environ):
            run(sys.executable, "-m", "scripts.models")
        return
    if args.command == "test":
        if not Path("tests/acceptance/runner.py").is_file():
            raise SystemExit("Role B acceptance runner is missing (tests/acceptance/runner.py)")
        os.environ["DAY28_ACCEPTANCE"] = "1"
        raise SystemExit(
            subprocess.run(
                [sys.executable, "-m", "tests.acceptance.runner"], check=False
            ).returncode
        )
    values = initialize() | os.environ
    compose = compose_command(values, a_only=args.a_only == "1")
    if args.command == "up":
        a_only = args.a_only == "1"
        write_seed(Path(".work/seed.sql"), int(os.environ.get("DAY28_SEED", "28")))
        services = set(
            subprocess.check_output([*compose, "config", "--services"], text=True).splitlines()
        )
        if not a_only:
            missing = FULL_SERVICES - services
            if missing:
                raise SystemExit("Role B Compose services missing: " + ", ".join(sorted(missing)))
            if not embedding_snapshot_ready(values):
                raise SystemExit("Embedding snapshot missing. Run make models first.")
            ensure_sandbox_image(values)
            start_gateway(compose, values)
            run(*compose, "up", "-d", "--build")
            wait_ready(compose, services, timeout=720)
            wait_for_initial_data(compose, values)
        else:
            run(*compose, "up", "-d", "--build", *sorted(DATA_SERVICES))
            wait_ready(compose, DATA_SERVICES)
    elif args.command == "verify":
        run(sys.executable, "-m", "scripts.verify", "--a-only", args.a_only)
    elif args.command == "stop":
        run(*compose, "stop")
    else:
        run(*compose, "ps", "-a")


if __name__ == "__main__":
    main()
