"""Flask application factory and REST API for Emergency Relief Multi-Agent Coordination."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from flask import Flask, jsonify, render_template, request
from pydantic import ValidationError

from backend.agents import (
    CoordinationBus,
    FleetTelemetryAgent,
    OrderDispatchCoordinatorAgent,
    RouteOptimizationAgent,
    SupplyInventoryAgent,
    WeatherHazardAgent,
)
from backend.config import AppConfig, load_config
from backend.schemas import (
    CreateOrderRequest,
    SimulateDisruptionRequest,
    SummarizeRequest,
    UpdateOrderPriorityRequest,
)
from backend.services.gemini_service import GeminiCoordinatorService
from backend.services.maps_service import MapsRoutingService


def create_app(config: AppConfig | None = None) -> Flask:
    """Create and configure the Flask application and multi-agent runtime."""
    base_dir = Path(__file__).resolve().parent
    resolved_config = config or load_config(base_dir)

    app = Flask(
        __name__,
        template_folder=str(base_dir / "templates"),
        static_folder=str(base_dir / "static"),
    )

    bus = CoordinationBus()
    gemini_service = GeminiCoordinatorService(resolved_config)
    maps_service = MapsRoutingService(resolved_config)

    hazard_agent = WeatherHazardAgent(bus)
    fleet_agent = FleetTelemetryAgent(bus)
    supply_agent = SupplyInventoryAgent(bus)
    route_agent = RouteOptimizationAgent(bus, maps_service)
    coordinator = OrderDispatchCoordinatorAgent(
        bus=bus,
        hazard_agent=hazard_agent,
        fleet_agent=fleet_agent,
        supply_agent=supply_agent,
        route_agent=route_agent,
        gemini_service=gemini_service,
    )

    app.extensions["coordinator"] = coordinator
    app.extensions["bus"] = bus
    app.extensions["config"] = resolved_config

    @app.after_request
    def add_security_headers(response: Any) -> Any:
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    def _service_modes() -> dict[str, Any]:
        return {
            "gemini_mode": gemini_service.mode,
            "maps_routing_mode": maps_service.mode,
            "map_tile_provider": (
                "google"
                if (resolved_config.map_tile_provider == "google" and resolved_config.maps_enabled)
                else "osm"
            ),
            "google_maps_js_enabled": resolved_config.maps_enabled,
            "google_maps_api_key": resolved_config.google_maps_api_key if resolved_config.maps_enabled else "",
            "google_maps_map_id": resolved_config.google_maps_map_id,
        }

    @app.get("/")
    def index() -> str:
        return render_template("index.html")

    @app.get("/api/health")
    def health() -> tuple[Any, int]:
        return (
            jsonify(
                {
                    "status": "ok",
                    "gemini_mode": gemini_service.mode,
                    "maps_routing_mode": maps_service.mode,
                }
            ),
            200,
        )

    @app.get("/api/state")
    def get_state() -> tuple[Any, int]:
        snapshot = bus.snapshot()
        snapshot["services"] = _service_modes()
        return jsonify(snapshot), 200

    @app.post("/api/orders")
    def create_order() -> tuple[Any, int]:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be valid JSON"}), 400
        try:
            validated = CreateOrderRequest.model_validate(payload)
        except ValidationError as exc:
            return jsonify({"error": "Validation failed", "details": exc.errors()}), 422

        try:
            order = coordinator.create_and_dispatch_order(validated)
        except KeyError as exc:
            return jsonify({"error": str(exc)}), 404

        snapshot = bus.snapshot()
        snapshot["services"] = _service_modes()
        return jsonify({"order": order, "state": snapshot}), 201

    @app.patch("/api/orders/<order_id>/priority")
    def update_order_priority(order_id: str) -> tuple[Any, int]:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be valid JSON"}), 400
        try:
            validated = UpdateOrderPriorityRequest.model_validate(payload)
        except ValidationError as exc:
            return jsonify({"error": "Validation failed", "details": exc.errors()}), 422

        try:
            order = coordinator.update_priority(order_id, validated.priority)
        except KeyError as exc:
            return jsonify({"error": str(exc)}), 404

        snapshot = bus.snapshot()
        snapshot["services"] = _service_modes()
        return jsonify({"order": order, "state": snapshot}), 200

    @app.post("/api/simulate/disruption")
    def simulate_disruption() -> tuple[Any, int]:
        payload = request.get_json(silent=True)
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be valid JSON"}), 400
        try:
            validated = SimulateDisruptionRequest.model_validate(payload)
        except ValidationError as exc:
            return jsonify({"error": "Validation failed", "details": exc.errors()}), 422

        try:
            result = coordinator.simulate_disruption(validated)
        except KeyError as exc:
            return jsonify({"error": str(exc)}), 404

        result["state"]["services"] = _service_modes()
        return jsonify(result), 200

    @app.post("/api/agents/summarize")
    def summarize() -> tuple[Any, int]:
        payload = request.get_json(silent=True)
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be valid JSON"}), 400
        try:
            validated = SummarizeRequest.model_validate(payload)
        except ValidationError as exc:
            return jsonify({"error": "Validation failed", "details": exc.errors()}), 422

        briefing = coordinator.generate_briefing(focus=validated.focus)
        snapshot = bus.snapshot()
        snapshot["services"] = _service_modes()
        return jsonify({"briefing": briefing, "state": snapshot}), 200

    @app.post("/api/reset")
    def reset() -> tuple[Any, int]:
        snapshot = coordinator.reset_simulation()
        snapshot["services"] = _service_modes()
        return jsonify({"state": snapshot}), 200

    return app


app = create_app()

if __name__ == "__main__":
    cfg = app.extensions["config"]
    app.run(host="127.0.0.1", port=cfg.port, debug=cfg.debug)
