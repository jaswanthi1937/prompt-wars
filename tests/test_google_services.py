"""Unit tests for AI briefing and multi-provider routing wrappers (OSRM, ORS, Google, and offline fallbacks)."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend.config import AppConfig
from backend.services.gemini_service import GeminiCoordinatorService
from backend.services.maps_service import MapsRoutingService
from backend.simulation_data import create_initial_state


class TestGoogleServices(unittest.TestCase):
    def test_gemini_offline_fallback_without_key(self) -> None:
        cfg = AppConfig("", "gemini-2.5-flash", "", "", 5000, False, routing_provider="offline")
        service = GeminiCoordinatorService(cfg)
        self.assertEqual(service.mode, "fallback")

        state = create_initial_state()
        briefing = service.synthesize_briefing(state, focus="logistics")
        self.assertEqual(briefing["provider"], "deterministic-fallback")
        self.assertIn("LOGISTICS BRIEFING", briefing["summary"])

    def test_gemini_live_success_and_error_fallback(self) -> None:
        cfg = AppConfig("test-gemini-key", "gemini-2.5-flash", "", "", 5000, False, routing_provider="offline")
        service = GeminiCoordinatorService(cfg)
        state = create_initial_state()

        mock_client = SimpleNamespace(
            models=SimpleNamespace(
                generate_content=lambda **kwargs: SimpleNamespace(text="Live Gemini operational summary.")
            )
        )
        with patch("backend.services.gemini_service.genai") as mock_genai:
            mock_genai.Client.return_value = mock_client
            briefing = service.synthesize_briefing(state)
            self.assertEqual(briefing["provider"], "google-gemini")
            self.assertEqual(briefing["summary"], "Live Gemini operational summary.")

            mock_genai.Client.side_effect = RuntimeError("Network unreachable")
            fallback = service.synthesize_briefing(state)
            self.assertEqual(fallback["provider"], "deterministic-fallback")
            self.assertTrue(len(fallback["summary"]) > 10)

    def test_routing_offline_osrm_ors_and_google_modes(self) -> None:
        state = create_initial_state()
        nodes = state["nodes"]
        edges = state["edges"]

        # 1. Offline Dijkstra fallback
        offline_cfg = AppConfig("", "gemini-2.5-flash", "", "", 5000, False, routing_provider="offline")
        offline_maps = MapsRoutingService(offline_cfg)
        self.assertEqual(offline_maps.mode, "offline-dijkstra")
        route = offline_maps.compute_safe_route("depot-north", "zone-south", nodes, edges)
        self.assertIsNotNone(route)
        assert route is not None
        self.assertEqual(route["provider"], "offline-dijkstra-hazard-avoidance")

        # 2. Keyless OSRM (OpenStreetMap) enrichment
        osrm_cfg = AppConfig("", "gemini-2.5-flash", "", "", 5000, False, routing_provider="osrm")
        osrm_maps = MapsRoutingService(osrm_cfg)
        self.assertEqual(osrm_maps.mode, "osrm")
        mock_osrm = SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"routes": [{"duration": 1320.0, "distance": 18200.0}]},
        )
        with patch("backend.services.maps_service.httpx.get", return_value=mock_osrm):
            osrm_route = osrm_maps.compute_safe_route("depot-north", "zone-south", nodes, edges)
            assert osrm_route is not None
            self.assertEqual(osrm_route["provider"], "osrm-openstreetmap")
            self.assertEqual(osrm_route["eta_min"], 22)
            self.assertEqual(osrm_route["distance_km"], 18.2)

        # 3. OpenRouteService (ORS) enrichment
        ors_cfg = AppConfig(
            "", "gemini-2.5-flash", "", "", 5000, False, routing_provider="ors", ors_api_key="test-ors-key"
        )
        ors_maps = MapsRoutingService(ors_cfg)
        self.assertEqual(ors_maps.mode, "openrouteservice")
        mock_ors = SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"routes": [{"summary": {"duration": 1440.0, "distance": 19100.0}}]},
        )
        with patch("backend.services.maps_service.httpx.post", return_value=mock_ors):
            ors_route = ors_maps.compute_safe_route("depot-north", "zone-south", nodes, edges)
            assert ors_route is not None
            self.assertEqual(ors_route["provider"], "openrouteservice")
            self.assertEqual(ors_route["eta_min"], 24)
            self.assertEqual(ors_route["distance_km"], 19.1)

        # 4. Optional Google Routes API v2 enrichment
        live_cfg = AppConfig("", "gemini-2.5-flash", "test-maps-key", "", 5000, False, routing_provider="google")
        live_maps = MapsRoutingService(live_cfg)
        self.assertEqual(live_maps.mode, "google-routes-v2")
        mock_google = SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"routes": [{"duration": "1500s", "distanceMeters": 19400}]},
        )
        with patch("backend.services.maps_service.httpx.post", return_value=mock_google):
            enriched = live_maps.compute_safe_route("depot-north", "zone-south", nodes, edges)
            assert enriched is not None
            self.assertEqual(enriched["provider"], "google-routes-v2")
            self.assertEqual(enriched["eta_min"], 25)
            self.assertEqual(enriched["distance_km"], 19.4)


if __name__ == "__main__":
    unittest.main()
