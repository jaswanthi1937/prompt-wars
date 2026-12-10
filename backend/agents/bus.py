"""Shared multi-agent coordination bus and thread-safe state store."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any

from backend.simulation_data import create_initial_state


class CoordinationBus:
    """Shared message bus and state repository connecting all 5 relief agents."""

    MAX_LOGS = 80

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._state: dict[str, Any] = create_initial_state()
        self._log_seq = 1

    @property
    def lock(self) -> threading.RLock:
        return self._lock

    @property
    def state(self) -> dict[str, Any]:
        return self._state

    def reset(self) -> None:
        """Restore initial baseline topology and clear logs."""
        with self._lock:
            self._state = create_initial_state()
            self._log_seq = 1

    def publish_event(
        self,
        agent: str,
        role: str,
        message: str,
        *,
        level: str = "info",
        correlation_id: str | None = None,
    ) -> dict[str, Any]:
        """Append a structured coordination event to the live agent decision feed."""
        with self._lock:
            entry = {
                "id": f"LOG-{self._log_seq:04d}",
                "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
                "agent": agent,
                "role": role,
                "level": level,
                "message": message,
                "correlation_id": correlation_id,
            }
            self._log_seq += 1
            logs = self._state["agent_logs"]
            logs.insert(0, entry)
            if len(logs) > self.MAX_LOGS:
                del logs[self.MAX_LOGS :]
            return entry

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-safe snapshot of current multi-agent operational state."""
        with self._lock:
            nodes = self._state["nodes"]
            edges = self._state["edges"]
            hazards = self._state["hazards"]
            orders = self._state["orders"]
            fleet = self._state["fleet"]
            suppliers = self._state["suppliers"]

            active_hazards = [h for h in hazards if h["active"]]
            dispatched_count = sum(1 for o in orders if o["status"] in {"dispatched", "rerouted"})
            rerouted_count = sum(1 for o in orders if o["status"] == "rerouted")
            blocked_count = sum(1 for o in orders if o["status"] == "blocked")
            available_vehicles = sum(1 for v in fleet if v["status"] == "available")

            return {
                "scenario_status": self._state["scenario_status"],
                "disruption_active": self._state["disruption_active"],
                "metrics": {
                    "active_hazards": len(active_hazards),
                    "blocked_corridors": sum(1 for e in edges if e["blocked"]),
                    "active_dispatches": dispatched_count,
                    "rerouted_orders": rerouted_count,
                    "blocked_orders": blocked_count,
                    "available_vehicles": available_vehicles,
                    "total_vehicles": len(fleet),
                },
                "nodes": list(nodes.values()),
                "edges": list(edges),
                "suppliers": list(suppliers),
                "fleet": list(fleet),
                "hazards": list(hazards),
                "orders": list(orders),
                "agent_logs": list(self._state["agent_logs"]),
            }
