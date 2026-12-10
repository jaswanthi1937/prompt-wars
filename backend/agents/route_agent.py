"""Agent 4: Route Optimization Agent."""

from __future__ import annotations

from typing import Any

from backend.agents.bus import CoordinationBus
from backend.services.maps_service import MapsRoutingService


class RouteOptimizationAgent:
    """Computes safe hazard-avoiding delivery paths and dynamically re-routes convoys."""

    NAME = "Route Optimization Agent"
    ROLE = "Safe Pathfinding"

    def __init__(self, bus: CoordinationBus, maps_service: MapsRoutingService) -> None:
        self._bus = bus
        self._maps_service = maps_service

    def plan_route(
        self,
        origin_node_id: str,
        destination_node_id: str,
        *,
        correlation_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Compute the lowest-risk route between origin and destination avoiding hazards."""
        with self._bus.lock:
            nodes = self._bus.state["nodes"]
            edges = self._bus.state["edges"]
            route = self._maps_service.compute_safe_route(
                origin_node_id,
                destination_node_id,
                nodes,
                edges,
            )
            if route is None:
                self._bus.publish_event(
                    self.NAME,
                    self.ROLE,
                    f"No safe unblocked route found from {origin_node_id} to {destination_node_id}.",
                    level="alert",
                    correlation_id=correlation_id,
                )
                return None

            corridor = " -> ".join(route["path"])
            self._bus.publish_event(
                self.NAME,
                self.ROLE,
                (
                    f"Computed safe route ({route['provider']}): {corridor} "
                    f"[{route['distance_km']} km, ETA {route['eta_min']} min]."
                ),
                level="info",
                correlation_id=correlation_id,
            )
            return route

    def reroute_impacted_orders(self, blocked_node_id: str) -> dict[str, list[str]]:
        """Re-compute routes for active orders whose paths cross a newly disrupted zone."""
        rerouted_ids: list[str] = []
        blocked_ids: list[str] = []

        with self._bus.lock:
            nodes = self._bus.state["nodes"]
            edges = self._bus.state["edges"]
            blocked_edge_pairs = {
                frozenset((e["from"], e["to"])) for e in edges if e.get("blocked")
            }

            for order in self._bus.state["orders"]:
                if order["status"] not in {"dispatched", "rerouted"}:
                    continue
                current_path: list[str] = order.get("route_path", [])
                crosses_blocked_node = blocked_node_id in current_path
                crosses_blocked_edge = any(
                    frozenset((current_path[i], current_path[i + 1])) in blocked_edge_pairs
                    for i in range(len(current_path) - 1)
                )
                if not (crosses_blocked_node or crosses_blocked_edge):
                    continue

                new_route = self._maps_service.compute_safe_route(
                    order["origin_node"],
                    order["target_zone_id"],
                    nodes,
                    edges,
                )
                if new_route is not None:
                    order["route_path"] = new_route["path"]
                    order["route_roads"] = new_route["roads"]
                    order["distance_km"] = new_route["distance_km"]
                    order["eta_min"] = new_route["eta_min"]
                    order["route_provider"] = new_route["provider"]
                    order["status"] = "rerouted"
                    order["reasoning"] = (
                        f"Autonomously re-routed around {blocked_node_id} via "
                        f"{' -> '.join(new_route['path'])} (ETA {new_route['eta_min']} min)."
                    )
                    rerouted_ids.append(order["id"])

                    for vehicle in self._bus.state["fleet"]:
                        if vehicle["id"] == order.get("vehicle_id"):
                            vehicle["status"] = "rerouting"
                            vehicle["eta_min"] = new_route["eta_min"]
                            break

                    self._bus.publish_event(
                        self.NAME,
                        self.ROLE,
                        (
                            f"Re-routed {order['id']} ({order['vehicle_id']}) away from {blocked_node_id}: "
                            f"{' -> '.join(new_route['path'])} ({new_route['eta_min']} min)."
                        ),
                        level="warn",
                        correlation_id=order["id"],
                    )
                else:
                    order["status"] = "blocked"
                    order["route_path"] = []
                    order["route_roads"] = []
                    order["reasoning"] = (
                        f"Order blocked: destination or corridors isolated by hazard at {blocked_node_id}."
                    )
                    blocked_ids.append(order["id"])
                    if order.get("vehicle_id"):
                        for vehicle in self._bus.state["fleet"]:
                            if vehicle["id"] == order["vehicle_id"]:
                                vehicle["status"] = "available"
                                vehicle["eta_min"] = 0
                                vehicle["assigned_order_id"] = None
                    self._bus.publish_event(
                        self.NAME,
                        self.ROLE,
                        f"Order {order['id']} marked BLOCKED — no safe corridor around {blocked_node_id}.",
                        level="alert",
                        correlation_id=order["id"],
                    )

        return {"rerouted": rerouted_ids, "blocked": blocked_ids}
