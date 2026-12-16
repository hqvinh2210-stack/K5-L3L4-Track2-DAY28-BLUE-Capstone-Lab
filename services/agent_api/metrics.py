"""Metrics cua agent-api. Ten co dinh theo docs/API-SPEC.md."""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Histogram

REGISTRY = CollectorRegistry(auto_describe=True)

AGENT_CHATS = Counter(
    "day28_agent_chats_total",
    "So luot chat theo ket qua",
    labelnames=("outcome",),
    registry=REGISTRY,
)
for outcome in ("done", "approval_required", "error"):
    AGENT_CHATS.labels(outcome=outcome)

AGENT_CHAT_SECONDS = Histogram(
    "day28_agent_chat_seconds",
    "Thoi gian mot luot chat",
    buckets=(0.5, 1, 2, 5, 10, 20, 30, 60),
    registry=REGISTRY,
)

TOOL_DENIED = Counter(
    "day28_agent_tool_denied_total",
    "So lan tu choi cong cu theo vai tro",
    labelnames=("tool", "role"),
    registry=REGISTRY,
)

SANDBOX_RUNS = Counter(
    "day28_sandbox_runs_total",
    "So lan goi sandbox qua agent",
    labelnames=("outcome",),
    registry=REGISTRY,
)
