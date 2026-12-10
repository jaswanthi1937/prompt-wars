"""Agent 1: Weather & Hazard Monitor Agent."""

from __future__ import annotations

from typing import Any

from backend.agents.bus import CoordinationBus


class WeatherHazardAgent:
    """Tracks weather conditions, flood zones, and dynamic risk scores."""

    NAME = "Weather & Hazard Monitor"
    ROLE = "Hazard Telemetry"

    def __init__(self, bus: CoordinationBus) -> None:
        self._bus = bus

    def assess_zone_risk(self, zone_id: str) -> dict[str, Any] | None:
        """Return current risk assessment for a node/zone."""
        with self._bus.lock:
            node = self._bus.state["nodes"].get(zone_id)
            if node is None:
                return None
            return {
                "zone_id": zone_id,
                "name": node["name"],
                "risk_score": node["risk_score"],
                "weather": node["weather"],
                "blocked": node["blocked"],
            }

    def trigger_disruption(
        self,
        zone_id: str,
        severity: str,
        description: str,
    ) -> dict[str, Any]:
        """Inject a flood or infrastructure disruption and block affected corridors."""
        with self._bus.lock:
            nodes = self._bus.state["nodes"]
            if zone_id not in nodes:
                raise KeyError(f"Unknown zone '{zone_id}'")

            target_node = nodes[zone_id]
            seq = self._bus.state["next_hazard_seq"]
            self._bus.state["next_hazard_seq"] += 1
            hazard_id = f"HAZ-{seq:02d}"

            risk_boost = {"low": 10, "moderate": 20, "high": 35, "critical": 50}.get(severity, 40)
            target_node["risk_score"] = min(100, target_node["risk_score"] + risk_boost)
            target_node["weather"] = "Flash Flood Warning" if severity in {"high", "critical"} else "Heavy Storm"

            blocked_edges: list[str] = []
            if severity in {"high", "critical"}:
                target_node["blocked"] = True
                for edge in self._bus.state["edges"]:
                    if edge["from"] == zone_id or edge["to"] == zone_id:
                        edge["blocked"] = True
                        blocked_edges.append(edge["road"])

            hazard = {
                "id": hazard_id,
                "node_id": zone_id,
                "title": f"{severity.title()} Disruption at {target_node['name']}",
                "severity": severity,
                "description": description,
                "active": True,
            }
            self._bus.state["hazards"].insert(0, hazard)
            self._bus.state["disruption_active"] = True
            self._bus.state["scenario_status"] = "disrupted"

            self._bus.publish_event(
                self.NAME,
                self.ROLE,
                (
                    f"ALERT [{severity.upper()}]: {description} at {target_node['name']} "
                    f"(risk={target_node['risk_score']}/100). "
                    f"Closed corridors: {', '.join(blocked_edges) if blocked_edges else 'none'}."
                ),
                level="alert" if severity in {"high", "critical"} else "warn",
                correlation_id=hazard_id,
            )
            return {
                "hazard": hazard,
                "blocked_edges": blocked_edges,
            }
