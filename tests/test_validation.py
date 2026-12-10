"""Unit tests for Pydantic input validation and text sanitization."""

from __future__ import annotations

import unittest

from pydantic import ValidationError

from backend.schemas import (
    CreateOrderRequest,
    SimulateDisruptionRequest,
    UpdateOrderPriorityRequest,
    sanitize_text,
)


class TestValidationAndSanitization(unittest.TestCase):
    def test_sanitize_strips_html_and_control_chars(self) -> None:
        raw = "  <script>alert('xss')</script>Eastshore\x00 Shelter\n  Post  "
        cleaned = sanitize_text(raw, 60)
        self.assertNotIn("<script>", cleaned)
        self.assertNotIn("\x00", cleaned)
        self.assertEqual(cleaned, "alert('xss')Eastshore Shelter Post")

    def test_create_order_valid_payload(self) -> None:
        req = CreateOrderRequest(
            target_zone_id="zone-east",
            item_type="medical_kits",
            quantity=25,
            priority="critical",
            requester_name="<b>Eastshore Clinic</b>",
            notes="Urgent insulin cooling supplies",
        )
        self.assertEqual(req.requester_name, "Eastshore Clinic")
        self.assertEqual(req.quantity, 25)

    def test_create_order_rejects_invalid_bounds_and_extra_fields(self) -> None:
        with self.assertRaises(ValidationError):
            CreateOrderRequest(
                target_zone_id="zone-east",
                item_type="water",
                quantity=0,
                priority="high",
                requester_name="Ops",
            )

        with self.assertRaises(ValidationError):
            CreateOrderRequest(
                target_zone_id="zone-east",
                item_type="water",
                quantity=10,
                priority="high",
                requester_name="Ops",
                unexpected_field="nope",  # type: ignore[call-arg]
            )

    def test_create_order_rejects_bad_zone_pattern(self) -> None:
        with self.assertRaises(ValidationError):
            CreateOrderRequest(
                target_zone_id="../etc/passwd",
                item_type="water",
                quantity=10,
                priority="standard",
                requester_name="Ops Post",
            )

    def test_priority_and_disruption_validation(self) -> None:
        prio = UpdateOrderPriorityRequest(priority="critical")
        self.assertEqual(prio.priority, "critical")

        with self.assertRaises(ValidationError):
            UpdateOrderPriorityRequest(priority="ultra")  # type: ignore[arg-type]

        disruption = SimulateDisruptionRequest(zone_id="junction-b", severity="high")
        self.assertEqual(disruption.severity, "high")


if __name__ == "__main__":
    unittest.main()
