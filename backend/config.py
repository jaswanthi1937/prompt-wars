"""Application configuration loaded strictly from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv_file(dotenv_path: Path) -> None:
    """Load simple KEY=VALUE pairs from a local .env file without overwriting OS env."""
    if not dotenv_path.is_file():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class AppConfig:
    """Immutable runtime configuration for the coordination platform."""

    gemini_api_key: str
    gemini_model: str
    google_maps_api_key: str
    google_maps_map_id: str
    port: int
    debug: bool
    routing_provider: str = "osrm"
    osrm_base_url: str = "https://router.project-osrm.org"
    ors_api_key: str = ""
    map_tile_provider: str = "osm"

    @property
    def gemini_enabled(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def maps_enabled(self) -> bool:
        return bool(self.google_maps_api_key)

    @property
    def ors_enabled(self) -> bool:
        return bool(self.ors_api_key)


def load_config(base_dir: Path | None = None) -> AppConfig:
    """Load configuration from environment variables and optional .env file."""
    root = base_dir or Path(__file__).resolve().parent.parent
    _load_dotenv_file(root / ".env")

    raw_port = os.environ.get("PORT", "5000")
    try:
        port = int(raw_port)
    except ValueError:
        port = 5000

    routing_provider = os.environ.get("ROUTING_PROVIDER", "osrm").strip().lower()
    if routing_provider not in {"osrm", "ors", "google", "offline"}:
        routing_provider = "osrm"

    map_tile_provider = os.environ.get("MAP_TILE_PROVIDER", "osm").strip().lower()
    if map_tile_provider not in {"osm", "google"}:
        map_tile_provider = "osm"

    return AppConfig(
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash",
        google_maps_api_key=os.environ.get("GOOGLE_MAPS_API_KEY", "").strip(),
        google_maps_map_id=os.environ.get("GOOGLE_MAPS_MAP_ID", "").strip(),
        port=port,
        debug=os.environ.get("FLASK_ENV", "").lower() == "development",
        routing_provider=routing_provider,
        osrm_base_url=(
            os.environ.get("OSRM_BASE_URL", "https://router.project-osrm.org").strip().rstrip("/")
            or "https://router.project-osrm.org"
        ),
        ors_api_key=os.environ.get("ORS_API_KEY", "").strip(),
        map_tile_provider=map_tile_provider,
    )
