# AegisMesh — Emergency Relief & Supply Chain Multi-Agent Coordinator

A lightweight, modular full-stack web platform for **Emergency Relief & Supply Chain Multi-Agent Coordination** during floods, natural disasters, and corridor disruptions.

## Architecture & Multi-Agent Network

Five specialized agents collaborate through a thread-safe shared coordination bus (`backend/agents/bus.py`):

1. **Weather & Hazard Monitor Agent** (`backend/agents/hazard_agent.py`): Tracks weather alerts, hazard zones, and dynamic risk scores; closes flooded nodes/corridors on critical disruptions.
2. **Fleet & Telemetry Agent** (`backend/agents/fleet_agent.py`): Tracks vehicle locations, fuel reserves, capacity, and ETAs; selects optimal standby vehicles and releases assets if corridors close.
3. **Supply & Inventory Agent** (`backend/agents/supply_agent.py`): Queries unblocked regional supply depots for water, medical kits, food packs, shelter tents, and generators, reserving stock atomically.
4. **Route Optimization Agent** (`backend/agents/route_agent.py`): Computes hazard-avoiding shortest-safe paths and autonomously re-routes active convoys when flood disruptions block bridges or roads.
5. **Order & Dispatch Coordinator Agent** (`backend/agents/dispatch_agent.py`): Synthesizes inputs from all four specialist agents to prioritize, dispatch, re-coordinate, and log transparent reasoning trails.

## Repository Structure

```text
├── .gitignore
├── .env.example
├── README.md
├── requirements.txt
├── app.py
├── backend/
│   ├── config.py
│   ├── schemas.py
│   ├── simulation_data.py
│   ├── services/
│   │   ├── gemini_service.py
│   │   └── maps_service.py
│   └── agents/
│       ├── bus.py
│       ├── hazard_agent.py
│       ├── fleet_agent.py
│       ├── supply_agent.py
│       ├── route_agent.py
│       └── dispatch_agent.py
├── static/
│   ├── css/styles.css
│   └── js/
│       ├── types.js
│       ├── api.js
│       ├── mapRenderer.js
│       └── app.js
├── templates/index.html
└── tests/
    ├── test_validation.py
    ├── test_routing_agents.py
    ├── test_google_services.py
    └── test_api_integration.py
```

## Map, Routing & AI Services Integration

Works out of the box with **zero paid API keys**:

- **Live Street Map (OpenStreetMap + Leaflet, keyless default)**: Configured via `MAP_TILE_PROVIDER=osm`. Dynamically loads Leaflet + OpenStreetMap/CARTO dark tiles for interactive zone/corridor/route visualization alongside the built-in offline SVG Tactical Grid. Optional Google Maps JS API (`MAP_TILE_PROVIDER=google` + `GOOGLE_MAPS_API_KEY`) is also supported.
- **Multi-Provider Safe Routing**:
  - `ROUTING_PROVIDER=osrm` (default, **keyless**): Uses the public OSRM OpenStreetMap router (`OSRM_BASE_URL`) to enrich verified hazard-avoiding paths with live road distance/ETA, automatically falling back to the local risk-weighted Dijkstra solver when offline.
  - `ROUTING_PROVIDER=ors`: Uses OpenRouteService with a free-tier `ORS_API_KEY`.
  - `ROUTING_PROVIDER=google`: Uses Google Routes API v2 with `GOOGLE_MAPS_API_KEY`.
  - `ROUTING_PROVIDER=offline`: Uses the local risk-weighted Dijkstra hazard-avoidance solver only.
- **Google Gemini API (`google-genai`)**: Configured via `GEMINI_API_KEY` and `GEMINI_MODEL` (default `gemini-2.5-flash`) in `.env`. Used exclusively on the backend by `GeminiCoordinatorService` (`backend/services/gemini_service.py`) to synthesize executive briefings, with a deterministic offline fallback when blank or unreachable.

## Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env   # Optional: add GEMINI_API_KEY / GOOGLE_MAPS_API_KEY
python app.py
```

Open `http://127.0.0.1:5000` in your browser. Click **"Simulate Flood / Route Disruption"** to flood the Rivergate Bridge corridor (`junction-b`) and watch the multi-agent mesh autonomously re-route active dispatches onto highland bypasses.

## Running Tests

Run the full unit and integration test suite with a single command:

```bash
python -m unittest discover -s tests -v
```

## Security & Accessibility Highlights

- Strict **Pydantic v2** schema validation (`extra="forbid"`, regex zone IDs, bounded quantities) and HTML/control-character sanitization.
- Zero unsafe `innerHTML` rendering in the frontend (`textContent` + `document.createElement` only) and security response headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
- Semantic HTML5 landmarks (`<header>`, `<nav>`, `<main>`, `<section>`, `<aside>`), skip link, high-contrast theme, keyboard-focusable map nodes, and `aria-live` polite/assertive regions.
