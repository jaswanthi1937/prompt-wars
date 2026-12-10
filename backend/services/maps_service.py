"""Multi-provider routing service (OSRM, OpenRouteService, Google Routes v2, and Dijkstra fallback)."""

from __future__ import annotations

import heapq
from typing import Any

import httpx

from backend.config import AppConfig

GOOGLE_ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
ORS_DIRECTIONS_URL = "https://api.openrouteservice.org/v2/directions/driving-car"


class MapsRoutingService:
    """Computes safe relief routes with hazard avoidance and optional live road metrics."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config

    @property
    def mode(self) -> str:
        provider = self._config.routing_provider
        if provider == "google" and self._config.maps_enabled:
            return "google-routes-v2"
        if provider == "ors" and self._config.ors_enabled:
            return "openrouteservice"
        if provider == "osrm":
            return "osrm"
        return "offline-dijkstra"

    def compute_safe_route(
        self,
        origin_id: str,
        destination_id: str,
        nodes: dict[str, dict[str, Any]],
        edges: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        """Compute lowest-risk shortest path avoiding blocked nodes and blocked corridors."""
        offline_route = self._dijkstra_safe_path(origin_id, destination_id, nodes, edges)
        if offline_route is None or len(offline_route["path"]) < 2:
            return offline_route

        waypoints = [nodes[nid] for nid in offline_route["path"]]
        live_metrics: dict[str, Any] | None = None
        provider_label = offline_route["provider"]

        if self._config.routing_provider == "google" and self._config.maps_enabled:
            live_metrics = self._query_google_routes(waypoints[0], waypoints[-1], waypoints[1:-1])
            provider_label = "google-routes-v2"
        elif self._config.routing_provider == "ors" and self._config.ors_enabled:
            live_metrics = self._query_ors_routes(waypoints)
            provider_label = "openrouteservice"
        elif self._config.routing_provider == "osrm":
            live_metrics = self._query_osrm_routes(waypoints)
            provider_label = "osrm-openstreetmap"

        if live_metrics is not None:
            offline_route["eta_min"] = live_metrics["eta_min"]
            offline_route["distance_km"] = live_metrics["distance_km"]
            offline_route["provider"] = provider_label
        return offline_route

    def _query_osrm_routes(self, waypoints: list[dict[str, Any]]) -> dict[str, Any] | None:
        coords = ";".join(f"{node['lng']},{node['lat']}" for node in waypoints)
        url = f"{self._config.osrm_base_url}/route/v1/driving/{coords}?overview=false"
        try:
            response = httpx.get(url, timeout=2.0)
            response.raise_for_status()
            data = response.json()
            routes = data.get("routes", [])
            if not routes:
                return None
            route = routes[0]
            return {
                "eta_min": max(1, round(float(route.get("duration", 0)) / 60.0)),
                "distance_km": round(float(route.get("distance", 0)) / 1000.0, 1),
            }
        except Exception:
            return None

    def _query_ors_routes(self, waypoints: list[dict[str, Any]]) -> dict[str, Any] | None:
        headers = {
            "Authorization": self._config.ors_api_key,
            "Content-Type": "application/json",
        }
        payload = {"coordinates": [[node["lng"], node["lat"]] for node in waypoints]}
        try:
            response = httpx.post(ORS_DIRECTIONS_URL, json=payload, headers=headers, timeout=3.0)
            response.raise_for_status()
            data = response.json()
            routes = data.get("routes", [])
            if not routes:
                return None
            summary = routes[0].get("summary", {})
            return {
                "eta_min": max(1, round(float(summary.get("duration", 0)) / 60.0)),
                "distance_km": round(float(summary.get("distance", 0)) / 1000.0, 1),
            }
        except Exception:
            return None

    def _query_google_routes(
        self,
        origin: dict[str, Any],
        destination: dict[str, Any],
        intermediates: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self._config.google_maps_api_key,
            "X-Goog-FieldMask": "routes.duration,routes.distanceMeters",
        }
        payload: dict[str, Any] = {
            "origin": {"location": {"latLng": {"latitude": origin["lat"], "longitude": origin["lng"]}}},
            "destination": {
                "location": {"latLng": {"latitude": destination["lat"], "longitude": destination["lng"]}}
            },
            "travelMode": "DRIVE",
            "routingPreference": "TRAFFIC_AWARE",
        }
        if intermediates:
            payload["intermediates"] = [
                {"location": {"latLng": {"latitude": node["lat"], "longitude": node["lng"]}}}
                for node in intermediates
            ]
        try:
            response = httpx.post(GOOGLE_ROUTES_URL, json=payload, headers=headers, timeout=3.0)
            response.raise_for_status()
            data = response.json()
            routes = data.get("routes", [])
            if not routes:
                return None
            route = routes[0]
            duration_raw = str(route.get("duration", "0s")).rstrip("s")
            seconds = float(duration_raw) if duration_raw else 0.0
            meters = float(route.get("distanceMeters", 0))
            return {
                "eta_min": max(1, round(seconds / 60.0)),
                "distance_km": round(meters / 1000.0, 1),
            }
        except Exception:
            return None

    @staticmethod
    def _dijkstra_safe_path(
        origin_id: str,
        destination_id: str,
        nodes: dict[str, dict[str, Any]],
        edges: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        if origin_id not in nodes or destination_id not in nodes:
            return None
        if nodes[origin_id].get("blocked") or nodes[destination_id].get("blocked"):
            return None
        if origin_id == destination_id:
            return {
                "path": [origin_id],
                "roads": [],
                "distance_km": 0.0,
                "eta_min": 0,
                "risk_penalty": float(nodes[origin_id].get("risk_score", 0)),
                "provider": "offline-dijkstra-hazard-avoidance",
            }

        adjacency: dict[str, list[tuple[str, dict[str, Any]]]] = {nid: [] for nid in nodes}
        for edge in edges:
            if edge.get("blocked"):
                continue
            src = edge["from"]
            dst = edge["to"]
            if nodes.get(src, {}).get("blocked") or nodes.get(dst, {}).get("blocked"):
                continue
            adjacency[src].append((dst, edge))
            adjacency[dst].append((src, edge))

        queue: list[tuple[float, str, list[str], list[str], float, int]] = [
            (0.0, origin_id, [origin_id], [], 0.0, 0)
        ]
        best_cost: dict[str, float] = {origin_id: 0.0}

        while queue:
            cost, current, path, roads, dist_km, eta_min = heapq.heappop(queue)
            if current == destination_id:
                return {
                    "path": path,
                    "roads": roads,
                    "distance_km": round(dist_km, 1),
                    "eta_min": eta_min,
                    "risk_penalty": round(cost, 1),
                    "provider": "offline-dijkstra-hazard-avoidance",
                }
            if cost > best_cost.get(current, float("inf")):
                continue

            for neighbor, edge in adjacency.get(current, []):
                node_risk = float(nodes[neighbor].get("risk_score", 0))
                step_cost = float(edge["base_time_min"]) + (node_risk * 0.22)
                new_cost = cost + step_cost
                if new_cost < best_cost.get(neighbor, float("inf")):
                    best_cost[neighbor] = new_cost
                    heapq.heappush(
                        queue,
                        (
                            new_cost,
                            neighbor,
                            [*path, neighbor],
                            [*roads, edge["road"]],
                            dist_km + float(edge["distance_km"]),
                            eta_min + int(edge["base_time_min"]),
                        ),
                    )
        return None
