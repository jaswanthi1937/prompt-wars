"""Pydantic validation schemas and input sanitization helpers."""

from __future__ import annotations

import html
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SupplyItemType = Literal[
    "water",
    "medical_kits",
    "food_packs",
    "shelter_tents",
    "generators",
]

OrderPriority = Literal["critical", "high", "standard"]
OrderStatus = Literal["pending", "dispatched", "rerouted", "blocked", "delivered"]
HazardSeverity = Literal["low", "moderate", "high", "critical"]

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def sanitize_text(value: str, max_length: int) -> str:
    """Strip control chars and HTML tags, collapse whitespace, and trim."""
    cleaned = _CONTROL_CHARS_RE.sub("", value)
    cleaned = _HTML_TAG_RE.sub("", cleaned)
    cleaned = html.unescape(cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned[:max_length].strip()


class CreateOrderRequest(BaseModel):
    """Validated payload for creating a new emergency relief order."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    target_zone_id: str = Field(..., min_length=2, max_length=40, pattern=r"^[a-z0-9-]+$")
    item_type: SupplyItemType
    quantity: int = Field(..., ge=1, le=500)
    priority: OrderPriority = "high"
    requester_name: str = Field(..., min_length=2, max_length=60)
    notes: str = Field(default="", max_length=240)

    @field_validator("requester_name")
    @classmethod
    def validate_requester(cls, value: str) -> str:
        sanitized = sanitize_text(value, 60)
        if len(sanitized) < 2:
            raise ValueError("requester_name must contain at least 2 valid characters")
        return sanitized

    @field_validator("notes")
    @classmethod
    def validate_notes(cls, value: str) -> str:
        return sanitize_text(value, 240)


class UpdateOrderPriorityRequest(BaseModel):
    """Validated payload for updating an order's dispatch priority."""

    model_config = ConfigDict(extra="forbid")

    priority: OrderPriority


class SimulateDisruptionRequest(BaseModel):
    """Optional parameters for triggering a flood or route disruption scenario."""

    model_config = ConfigDict(extra="forbid")

    zone_id: str = Field(default="junction-b", min_length=2, max_length=40, pattern=r"^[a-z0-9-]+$")
    severity: HazardSeverity = "critical"
    description: str = Field(
        default="Flash flood surge submerging Rivergate Bridge corridor",
        max_length=200,
    )

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        sanitized = sanitize_text(value, 200)
        return sanitized or "Flash flood disruption reported"


class SummarizeRequest(BaseModel):
    """Validated request for generating an operational briefing."""

    model_config = ConfigDict(extra="forbid")

    focus: str = Field(default="overall", max_length=80)

    @field_validator("focus")
    @classmethod
    def validate_focus(cls, value: str) -> str:
        return sanitize_text(value, 80) or "overall"
