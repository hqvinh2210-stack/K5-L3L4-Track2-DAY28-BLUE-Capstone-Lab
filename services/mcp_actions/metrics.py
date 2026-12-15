"""Metrics dung chung cho cac MCP server cua B. Ten co dinh theo docs/API-SPEC.md."""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter

REGISTRY = CollectorRegistry(auto_describe=True)

TOOL_CALLS = Counter(
    "day28_mcp_tool_calls_total",
    "So lan goi cong cu MCP theo ket qua",
    labelnames=("tool", "outcome"),
    registry=REGISTRY,
)

TOOL_DENIED = Counter(
    "day28_agent_tool_denied_total",
    "So lan tu choi cong cu theo vai tro",
    labelnames=("tool", "role"),
    registry=REGISTRY,
)
