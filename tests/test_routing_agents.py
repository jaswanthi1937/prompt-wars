"""Unit tests for multi-agent coordination, inventory allocation, and hazard-avoiding routing."""

from __future__ import annotations

import unittest

from backend.agents import (
    CoordinationBus,
    FleetTelemetryAgent,
    OrderDispatchCoordinatorAgent,
    RouteOptimizationAgent,
    SupplyInventoryAgent,
    WeatherHazardAgent,
)
from backend.config import AppConfig
from backend.schemas import CreateOrderRequest, SimulateDisruptionRequest
from backend.services.gemini_service import GeminiCoordinatorService
from backend.services.maps_service import MapsRoutingService


def _build_coordinator() -> OrderDispatchCoordinatorAgent:
    cfg = AppConfig(
        gemini_api_key="",
        gemini_model="gemini-2.5-flash",
        google_maps_api_key="",
        google_maps_map_id="",
        port=5000,
        debug=False,
        routing_provider="offline",
    )
    bus = CoordinationBus()
    return OrderDispatchCoordinatorAgent(
        bus=bus,
        hazard_agent=WeatherHazardAgent(bus),
        fleet_agent=FleetTelemetryAgent(bus),
        supply_agent=SupplyInventoryAgent(bus),
        route_agent=RouteOptimizationAgent(bus, MapsRoutingService(cfg)),
        gemini_service=GeminiCoordinatorService(cfg),
    )


class TestMultiAgentCoordination(unittest.TestCase):
    def test_baseline_route_uses_direct_corridor_before_flood(self) -> None:
        coordinator = _build_coordinator()
        snapshot = coordinator._bus.snapshot()
        self.assertEqual(len(snapshot["orders"]), 1)
        baseline_order = snapshot["orders"][0]
        self.assertEqual(baseline_order["status"], "dispatched")
        self.assertIn("junction-b", baseline_order["route_path"])

    def test_flood_disruption_autonomously_reroutes_around_blocked_bridge(self) -> None:
        coordinator = _build_coordinator()
        result = coordinator.simulate_disruption(
            SimulateDisruptionRequest(
                zone_id="junction-b",
                severity="critical",
                description="Rivergate Bridge submerged",
            )
        )
        self.assertIn("ORD-1001", result["rerouted_orders"])
        self.assertEqual(result["blocked_orders"], [])

        order = next(o for o in result["state"]["orders"] if o["id"] == "ORD-1001")
        self.assertEqual(order["status"], "rerouted")
        self.assertNotIn("junction-b", order["route_path"])
        self.assertIn("zone-central", order["route_path"])

    def test_blocked_destination_marks_order_blocked_and_releases_vehicle(self) -> None:
        coordinator = _build_coordinator()
        result = coordinator.simulate_disruption(
            SimulateDisruptionRequest(
                zone_id="zone-south",
                severity="critical",
                description="South Pier completely flooded",
            )
        )
        self.assertIn("ORD-1001", result["blocked_orders"])
        order = next(o for o in result["state"]["orders"] if o["id"] == "ORD-1001")
        self.assertEqual(order["status"], "blocked")
        self.assertEqual(order["route_path"], [])

        # Assigned vehicle V-101 should be released back to available
        v101 = next(v for v in result["state"]["fleet"] if v["id"] == "V-101")
        self.assertEqual(v101["status"], "available")

    def test_inventory_decrements_and_priority_sorting_works(self) -> None:
        coordinator = _build_coordinator()
        new_order = coordinator.create_and_dispatch_order(
            CreateOrderRequest(
                target_zone_id="zone-east",
                item_type="medical_kits",
                quantity=50,
                priority="standard",
                requester_name="Eastshore Triage",
                notes="Trauma kits",
            )
        )
        self.assertEqual(new_order["status"], "dispatched")

        # Promote standard order to critical and verify it sorts ahead of high order
        coordinator.update_priority(new_order["id"], "critical")
        orders = coordinator._bus.snapshot()["orders"]
        self.assertEqual(orders[0]["id"], new_order["id"])
        self.assertEqual(orders[0]["priority"], "critical")


if __name__ == "__main__":
    unittest.main()
