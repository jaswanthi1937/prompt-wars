"""Agent 3: Supply & Inventory Agent."""

from __future__ import annotations

from typing import Any

from backend.agents.bus import CoordinationBus


class SupplyInventoryAgent:
    """Queries regional suppliers and reserves essential relief inventory."""

    NAME = "Supply & Inventory Agent"
    ROLE = "Stock Allocation"

    def __init__(self, bus: CoordinationBus) -> None:
        self._bus = bus

    def reserve_supplies(
        self,
        item_type: str,
        quantity: int,
        *,
        correlation_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Find an unblocked supplier with sufficient stock and reserve the requested quantity."""
        with self._bus.lock:
            nodes = self._bus.state["nodes"]
            eligible = [
                sup
                for sup in self._bus.state["suppliers"]
                if not nodes[sup["node_id"]]["blocked"]
                and sup["inventory"].get(item_type, 0) >= quantity
            ]
            if not eligible:
                self._bus.publish_event(
                    self.NAME,
                    self.ROLE,
                    f"Stock check failed: no unblocked depot has {quantity}x {item_type}.",
                    level="warn",
                    correlation_id=correlation_id,
                )
                return None

            # Prefer operational hubs and depots with deeper reserves
            eligible.sort(
                key=lambda sup: (
                    0 if sup["status"] == "operational" else 1,
                    -sup["inventory"].get(item_type, 0),
                )
            )
            chosen = eligible[0]
            chosen["inventory"][item_type] -= quantity
            remaining = chosen["inventory"][item_type]

            self._bus.publish_event(
                self.NAME,
                self.ROLE,
                (
                    f"Reserved {quantity}x {item_type} from {chosen['name']} "
                    f"({remaining} units remaining)."
                ),
                level="info",
                correlation_id=correlation_id,
            )
            return chosen
