"""Agent 2: Fleet & Telemetry Agent."""

from __future__ import annotations

from typing import Any

from backend.agents.bus import CoordinationBus


class FleetTelemetryAgent:
    """Tracks relief vehicle locations, fuel, capacity, and ETA updates."""

    NAME = "Fleet & Telemetry Agent"
    ROLE = "Vehicle Readiness"

    def __init__(self, bus: CoordinationBus) -> None:
        self._bus = bus

    def select_vehicle(
        self,
        supplier_node_id: str,
        required_units: int,
        *,
        correlation_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Select the best available vehicle with sufficient capacity and fuel."""
        with self._bus.lock:
            candidates = [
                v
                for v in self._bus.state["fleet"]
                if v["status"] == "available"
                and v["capacity_units"] >= required_units
                and v["fuel_pct"] >= 25
                and not self._bus.state["nodes"][v["current_node"]]["blocked"]
            ]
            if not candidates:
                self._bus.publish_event(
                    self.NAME,
                    self.ROLE,
                    f"No available vehicle can carry {required_units} units from {supplier_node_id}.",
                    level="warn",
                    correlation_id=correlation_id,
                )
                return None

            # Prefer vehicles already co-located at the supplier depot, then highest fuel/capacity fit
            candidates.sort(
                key=lambda v: (
                    0 if v["current_node"] == supplier_node_id else 1,
                    -v["fuel_pct"],
                    v["capacity_units"],
                )
            )
            chosen = candidates[0]
            self._bus.publish_event(
                self.NAME,
                self.ROLE,
                (
                    f"Selected {chosen['id']} ({chosen['callsign']}) at {chosen['current_node']} — "
                    f"fuel {chosen['fuel_pct']}%, capacity {chosen['capacity_units']} units."
                ),
                level="info",
                correlation_id=correlation_id,
            )
            return chosen

    def assign_vehicle(
        self,
        vehicle_id: str,
        order_id: str,
        eta_min: int,
        *,
        status: str = "en_route",
    ) -> None:
        """Assign vehicle to an order and update telemetry status and ETA."""
        with self._bus.lock:
            for vehicle in self._bus.state["fleet"]:
                if vehicle["id"] == vehicle_id:
                    vehicle["status"] = status
                    vehicle["eta_min"] = eta_min
                    vehicle["assigned_order_id"] = order_id
                    break

    def release_vehicle(self, vehicle_id: str) -> None:
        """Mark a vehicle as available when an order becomes blocked."""
        with self._bus.lock:
            for vehicle in self._bus.state["fleet"]:
                if vehicle["id"] == vehicle_id:
                    vehicle["status"] = "available"
                    vehicle["eta_min"] = 0
                    vehicle["assigned_order_id"] = None
                    break
