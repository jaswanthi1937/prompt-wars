"""Google Gemini API service for emergency briefing synthesis with deterministic fallback."""

from __future__ import annotations

from typing import Any

from backend.config import AppConfig

try:
    from google import genai
except ImportError:  # pragma: no cover - optional dependency fallback
    genai = None  # type: ignore[assignment]


class GeminiCoordinatorService:
    """Wraps Google Gemini (`google-genai`) with an offline deterministic synthesizer."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config

    @property
    def mode(self) -> str:
        return "live" if (self._config.gemini_enabled and genai is not None) else "fallback"

    def synthesize_briefing(self, state: dict[str, Any], focus: str = "overall") -> dict[str, Any]:
        """Generate an executive coordination briefing from live multi-agent state."""
        deterministic = self._deterministic_briefing(state, focus)

        if not self._config.gemini_enabled or genai is None:
            return {
                "provider": "deterministic-fallback",
                "model": "offline-synthesizer",
                "summary": deterministic,
            }

        prompt = self._build_prompt(state, focus)
        try:
            client = genai.Client(api_key=self._config.gemini_api_key)
            response = client.models.generate_content(
                model=self._config.gemini_model,
                contents=prompt,
            )
            text = (getattr(response, "text", None) or "").strip()
            if not text:
                raise ValueError("Empty Gemini response")
            return {
                "provider": "google-gemini",
                "model": self._config.gemini_model,
                "summary": text,
            }
        except Exception:
            return {
                "provider": "deterministic-fallback",
                "model": "offline-synthesizer",
                "summary": deterministic,
            }

    @staticmethod
    def _build_prompt(state: dict[str, Any], focus: str) -> str:
        active_hazards = [h for h in state.get("hazards", []) if h.get("active")]
        orders = state.get("orders", [])
        dispatched = [o for o in orders if o.get("status") in {"dispatched", "rerouted"}]
        blocked = [o for o in orders if o.get("status") == "blocked"]
        available_fleet = [v for v in state.get("fleet", []) if v.get("status") == "available"]

        return (
            "You are the Emergency Relief Multi-Agent Coordinator briefing an operations officer. "
            f"Focus: {focus}. Keep it concise (3-4 sentences), actionable, and factual.\n"
            f"Scenario status: {state.get('scenario_status')}; "
            f"Active hazards: {len(active_hazards)} ({[h.get('title') for h in active_hazards]}); "
            f"Orders dispatched/rerouted: {len(dispatched)}, blocked: {len(blocked)}; "
            f"Available vehicles: {len(available_fleet)}."
        )

    @staticmethod
    def _deterministic_briefing(state: dict[str, Any], focus: str) -> str:
        hazards = [h for h in state.get("hazards", []) if h.get("active")]
        critical_hazards = [h for h in hazards if h.get("severity") in {"high", "critical"}]
        orders = state.get("orders", [])
        active_orders = [o for o in orders if o.get("status") in {"dispatched", "rerouted"}]
        rerouted = [o for o in orders if o.get("status") == "rerouted"]
        blocked = [o for o in orders if o.get("status") == "blocked"]
        available_fleet = [v for v in state.get("fleet", []) if v.get("status") == "available"]

        hazard_summary = (
            f"{len(critical_hazards)} critical/high-severity hazard(s) active"
            if critical_hazards
            else f"{len(hazards)} advisory hazard(s) monitored"
        )
        route_note = (
            f" {len(rerouted)} active convoy(s) autonomously re-routed onto highland bypasses."
            if rerouted
            else ""
        )
        blocked_note = (
            f" Attention: {len(blocked)} order(s) currently blocked awaiting safe corridor."
            if blocked
            else ""
        )
        return (
            f"[{focus.upper()} BRIEFING] Status is {state.get('scenario_status', 'monitoring').upper()}: "
            f"{hazard_summary}. {len(active_orders)} relief dispatch(es) active with "
            f"{len(available_fleet)} standby vehicle(s) ready.{route_note}{blocked_note}"
        )
