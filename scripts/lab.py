import argparse
import os
import subprocess
import sys
from pathlib import Path

from scripts.init_env import ROOT, initialize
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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("models", "up", "verify", "test", "stop", "status"))
    parser.add_argument("--a-only", choices=("0", "1"), default="0")
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.command == "models":
        if not Path("models/embed/config.json").is_file():
            run(sys.executable, "-m", "scripts.models")
        return
    if args.command == "test":
        if not Path("tests/acceptance/runner.py").is_file():
            raise SystemExit("Role B acceptance runner is missing (tests/acceptance/runner.py)")
        os.environ["DAY28_ACCEPTANCE"] = "1"
        run(sys.executable, "-m", "tests.acceptance.runner")
        return
    initialize()
    if args.command == "up":
        a_only = args.a_only == "1"
        write_seed(Path(".work/seed.sql"), int(os.environ.get("DAY28_SEED", "28")))
        services = set(
            subprocess.check_output([*COMPOSE, "config", "--services"], text=True).splitlines()
        )
        if not a_only:
            missing = FULL_SERVICES - services
            if missing:
                raise SystemExit("Role B Compose services missing: " + ", ".join(sorted(missing)))
            if not Path("models/embed/config.json").is_file():
                raise SystemExit("Embedding snapshot missing. Run make models first.")
            run(*COMPOSE, "up", "-d", "--build")
            wait_ready(COMPOSE, services)
        else:
            run(*COMPOSE, "up", "-d", "--build", *sorted(DATA_SERVICES))
            wait_ready(COMPOSE, DATA_SERVICES)
    elif args.command == "verify":
        run(sys.executable, "-m", "scripts.verify", "--a-only", args.a_only)
    elif args.command == "stop":
        run(*COMPOSE, "stop")
    else:
        run(*COMPOSE, "ps", "-a")


if __name__ == "__main__":
    main()
