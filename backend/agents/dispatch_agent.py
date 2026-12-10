"""Agent 5: Order & Dispatch Coordinator Agent."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend.agents.bus import CoordinationBus
from backend.agents.fleet_agent import FleetTelemetryAgent
from backend.agents.hazard_agent import WeatherHazardAgent
from backend.agents.route_agent import RouteOptimizationAgent
from backend.agents.supply_agent import SupplyInventoryAgent
from backend.schemas import CreateOrderRequest, SimulateDisruptionRequest
from backend.services.gemini_service import GeminiCoordinatorService


class OrderDispatchCoordinatorAgent:
    """Synthesizes inputs from all 4 specialist agents to dispatch & re-coordinate relief."""

    NAME = "Order & Dispatch Coordinator"
    ROLE = "Central Synthesis"

    PRIORITY_RANK = {"critical": 0, "high": 1, "standard": 2}

    def __init__(
        self,
        bus: CoordinationBus,
        hazard_agent: WeatherHazardAgent,
        fleet_agent: FleetTelemetryAgent,
        supply_agent: SupplyInventoryAgent,
        route_agent: RouteOptimizationAgent,
        gemini_service: GeminiCoordinatorService,
    ) -> None:
        self._bus = bus
        self._hazard = hazard_agent
        self._fleet = fleet_agent
        self._supply = supply_agent
        self._route = route_agent
        self._gemini = gemini_service
        self.seed_baseline_dispatch()

    def seed_baseline_dispatch(self) -> None:
        """Create an active initial relief convoy so live route & agent telemetry show on load."""
        if self._bus.state["orders"]:
            return
        self._bus.publish_event(
            self.NAME,
            self.ROLE,
            "Multi-agent coordination mesh initialized. Monitoring coastal & river zones.",
            level="info",
        )
        baseline = CreateOrderRequest(
            target_zone_id="zone-south",
            item_type="water",
            quantity=80,
            priority="high",
            requester_name="South Pier Command",
            notes="Baseline potable water replenishment ahead of high tide",
        )
        self.create_and_dispatch_order(baseline)

    def reset_simulation(self) -> dict[str, Any]:
        """Reset all simulation state to baseline and re-seed initial coordination."""
        self._bus.reset()
        self.seed_baseline_dispatch()
        return self._bus.snapshot()

    def create_and_dispatch_order(self, req: CreateOrderRequest) -> dict[str, Any]:
        """Coordinate Hazard, Supply, Fleet, and Route agents to fulfill a relief order."""
        with self._bus.lock:
            nodes = self._bus.state["nodes"]
            if req.target_zone_id not in nodes:
                raise KeyError(f"Unknown target zone '{req.target_zone_id}'")

            seq = self._bus.state["next_order_seq"]
            self._bus.state["next_order_seq"] += 1
            order_id = f"ORD-{seq}"

            zone_assessment = self._hazard.assess_zone_risk(req.target_zone_id)
            assert zone_assessment is not None

            supplier = self._supply.reserve_supplies(
                req.item_type,
                req.quantity,
                correlation_id=order_id,
            )
            vehicle = (
                self._fleet.select_vehicle(
                    supplier["node_id"],
                    req.quantity,
                    correlation_id=order_id,
                )
                if supplier
                else None
            )
            route = (
                self._route.plan_route(
                    supplier["node_id"],
                    req.target_zone_id,
                    correlation_id=order_id,
                )
                if supplier and vehicle
                else None
            )

            if supplier and vehicle and route:
                status = "dispatched"
                self._fleet.assign_vehicle(vehicle["id"], order_id, route["eta_min"])
                reasoning = (
                    f"Dispatched {vehicle['id']} from {supplier['name']} with {req.quantity}x "
                    f"{req.item_type} via {' -> '.join(route['path'])} "
                    f"(zone risk {zone_assessment['risk_score']}/100, ETA {route['eta_min']} min)."
                )
                self._bus.publish_event(
                    self.NAME,
                    self.ROLE,
                    f"Dispatched {order_id} [{req.priority.upper()}] -> {req.target_zone_id}: {reasoning}",
                    level="success",
                    correlation_id=order_id,
                )
            else:
                status = "blocked" if zone_assessment["blocked"] or (supplier and vehicle and route is None) else "pending"
                missing_parts = []
                if supplier is None:
                    missing_parts.append("insufficient inventory")
                if vehicle is None:
                    missing_parts.append("no available vehicle")
                if supplier and vehicle and route is None:
                    missing_parts.append("all corridors blocked by hazards")
                reasoning = f"Order held ({status}): {', '.join(missing_parts) or 'awaiting resources'}."
                self._bus.publish_event(
                    self.NAME,
                    self.ROLE,
                    f"Order {order_id} could not dispatch immediately: {reasoning}",
                    level="warn",
                    correlation_id=order_id,
                )

            order = {
                "id": order_id,
                "created_at": datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
                "target_zone_id": req.target_zone_id,
                "target_zone_name": zone_assessment["name"],
                "item_type": req.item_type,
                "quantity": req.quantity,
                "priority": req.priority,
                "requester_name": req.requester_name,
                "notes": req.notes,
                "status": status,
                "origin_node": supplier["node_id"] if supplier else None,
                "supplier_name": supplier["name"] if supplier else None,
                "vehicle_id": vehicle["id"] if vehicle else None,
                "route_path": route["path"] if route else [],
                "route_roads": route["roads"] if route else [],
                "distance_km": route["distance_km"] if route else 0.0,
                "eta_min": route["eta_min"] if route else 0,
                "route_provider": route["provider"] if route else "none",
                "reasoning": reasoning,
            }
            self._bus.state["orders"].append(order)
            self._sort_orders()
            return order

    def update_priority(self, order_id: str, priority: str) -> dict[str, Any]:
        """Update an order's priority and log coordinator re-ranking."""
        with self._bus.lock:
            target = next((o for o in self._bus.state["orders"] if o["id"] == order_id), None)
            if target is None:
                raise KeyError(f"Unknown order '{order_id}'")

            old_priority = target["priority"]
            target["priority"] = priority
            self._sort_orders()
            self._bus.publish_event(
                self.NAME,
                self.ROLE,
                f"Reprioritized {order_id} from {old_priority.upper()} to {priority.upper()}.",
                level="info",
                correlation_id=order_id,
            )
            return target

    def simulate_disruption(self, req: SimulateDisruptionRequest) -> dict[str, Any]:
        """Trigger a disaster disruption and run autonomous multi-agent re-coordination."""
        with self._bus.lock:
            hazard_result = self._hazard.trigger_disruption(
                req.zone_id,
                req.severity,
                req.description,
            )
            reroute_result = self._route.reroute_impacted_orders(req.zone_id)

            summary_msg = (
                f"Autonomous re-coordination complete for {req.zone_id}: "
                f"{len(reroute_result['rerouted'])} order(s) re-routed, "
                f"{len(reroute_result['blocked'])} order(s) blocked."
            )
            self._bus.publish_event(
                self.NAME,
                self.ROLE,
                summary_msg,
                level="success" if reroute_result["rerouted"] else "warn",
                correlation_id=hazard_result["hazard"]["id"],
            )
            return {
                "hazard": hazard_result["hazard"],
                "blocked_edges": hazard_result["blocked_edges"],
                "rerouted_orders": reroute_result["rerouted"],
                "blocked_orders": reroute_result["blocked"],
                "state": self._bus.snapshot(),
            }

    def generate_briefing(self, focus: str = "overall") -> dict[str, Any]:
        """Synthesize an operational briefing using Gemini API or offline fallback."""
        snapshot = self._bus.snapshot()
        briefing = self._gemini.synthesize_briefing(snapshot, focus=focus)
        self._bus.publish_event(
            self.NAME,
            "Gemini Briefing",
            f"Generated {briefing['provider']} briefing ({briefing['model']}).",
            level="info",
        )
        return briefing

    def _sort_orders(self) -> None:
        self._bus.state["orders"].sort(
            key=lambda o: (self.PRIORITY_RANK.get(o["priority"], 9), o["id"])
        )
