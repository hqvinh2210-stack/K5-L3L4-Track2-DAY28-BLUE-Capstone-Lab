"""Metrics cua research-agent."""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter

REGISTRY = CollectorRegistry(auto_describe=True)

A2A_TASKS = Counter(
    "day28_a2a_tasks_total",
    "So tac vu A2A theo ket qua",
    labelnames=("outcome",),
    registry=REGISTRY,
)
