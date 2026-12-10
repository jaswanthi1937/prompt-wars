"""Integration tests for Flask endpoints, error handling, and HTML accessibility."""

from __future__ import annotations

import unittest

from app import create_app
from backend.config import AppConfig


class TestApiIntegration(unittest.TestCase):
    def setUp(self) -> None:
        cfg = AppConfig(
            gemini_api_key="secret-should-never-leak",
            gemini_model="gemini-2.5-flash",
            google_maps_api_key="",
            google_maps_map_id="",
            port=5000,
            debug=False,
            routing_provider="offline",
        )
        self.app = create_app(cfg)
        self.client = self.app.test_client()

    def test_index_renders_semantic_accessible_html_and_security_headers(self) -> None:
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)

        self.assertIn("<main", html)
        self.assertIn("<nav", html)
        self.assertIn("<section", html)
        self.assertIn('aria-live="polite"', html)
        self.assertIn('aria-live="assertive"', html)
        self.assertIn("skip-link", html)
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")

    def test_state_endpoint_never_leaks_gemini_key(self) -> None:
        resp = self.client.get("/api/state")
        self.assertEqual(resp.status_code, 200)
        raw_json = resp.get_data(as_text=True)
        self.assertNotIn("secret-should-never-leak", raw_json)

        data = resp.get_json()
        self.assertEqual(data["scenario_status"], "monitoring")
        self.assertEqual(len(data["orders"]), 1)

    def test_order_creation_validation_and_priority_flow(self) -> None:
        bad_resp = self.client.post("/api/orders", json={"target_zone_id": "zone-east", "quantity": 9999})
        self.assertEqual(bad_resp.status_code, 422)

        unknown_zone = self.client.post(
            "/api/orders",
            json={
                "target_zone_id": "zone-missing",
                "item_type": "water",
                "quantity": 10,
                "priority": "high",
                "requester_name": "Ops Team",
            },
        )
        self.assertEqual(unknown_zone.status_code, 404)

        ok_resp = self.client.post(
            "/api/orders",
            json={
                "target_zone_id": "zone-east",
                "item_type": "food_packs",
                "quantity": 30,
                "priority": "standard",
                "requester_name": "Eastshore Shelter",
                "notes": "<script>alert(1)</script>Deliver to gate B",
            },
        )
        self.assertEqual(ok_resp.status_code, 201)
        order = ok_resp.get_json()["order"]
        self.assertEqual(order["status"], "dispatched")
        self.assertNotIn("<script>", order["notes"])

        prio_resp = self.client.patch(f"/api/orders/{order['id']}/priority", json={"priority": "critical"})
        self.assertEqual(prio_resp.status_code, 200)
        self.assertEqual(prio_resp.get_json()["order"]["priority"], "critical")

    def test_disruption_summarize_and_reset_flow(self) -> None:
        disrupt_resp = self.client.post("/api/simulate/disruption", json={})
        self.assertEqual(disrupt_resp.status_code, 200)
        payload = disrupt_resp.get_json()
        self.assertIn("ORD-1001", payload["rerouted_orders"])
        self.assertTrue(payload["state"]["disruption_active"])
        self.assertGreaterEqual(payload["state"]["metrics"]["blocked_corridors"], 3)

        brief_resp = self.client.post("/api/agents/summarize", json={"focus": "flood"})
        self.assertEqual(brief_resp.status_code, 200)
        self.assertIn("summary", brief_resp.get_json()["briefing"])

        reset_resp = self.client.post("/api/reset", json={})
        self.assertEqual(reset_resp.status_code, 200)
        self.assertFalse(reset_resp.get_json()["state"]["disruption_active"])


if __name__ == "__main__":
    unittest.main()
