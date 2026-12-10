// @ts-check
/**
 * Renders the Tactical SVG Zone Map and live Street Map (OpenStreetMap/Leaflet or optional Google Maps).
 */

const SVG_NS = "http://www.w3.org/2000/svg";
const VIEWBOX_W = 740;
const VIEWBOX_H = 430;

/**
 * @param {string} tag
 * @param {Record<string, string | number>} attrs
 * @returns {SVGElement}
 */
function svgEl(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, val] of Object.entries(attrs)) {
    node.setAttribute(key, String(val));
  }
  return node;
}

export class TacticalMapRenderer {
  /**
   * @param {SVGSVGElement} svgElement
   * @param {HTMLElement} overlayContainer
   * @param {(zoneId: string) => void} onSelectZone
   */
  constructor(svgElement, overlayContainer, onSelectZone) {
    this.svg = svgElement;
    this.overlay = overlayContainer;
    this.onSelectZone = onSelectZone;

    // Leaflet (OpenStreetMap) state
    this.leafletMap = null;
    this.leafletLayerGroup = null;
    this.leafletLoaded = false;

    // Optional Google Maps state
    this.googleMap = null;
    /** @type {any[]} */
    this.googleOverlays = [];
    this.googleScriptLoaded = false;
  }

  /**
   * Render the interactive offline-capable SVG corridor & hazard map.
   * @param {import("./types.js").CoordinationState} state
   * @param {string | null} selectedZoneId
   */
  renderSvg(state, selectedZoneId) {
    this.svg.replaceChildren();
    this.overlay.replaceChildren();

    /** @type {Record<string, import("./types.js").ZoneNode>} */
    const nodeById = {};
    for (const node of state.nodes) {
      nodeById[node.id] = node;
    }

    // Background tactical grid
    this.svg.appendChild(
      svgEl("rect", { x: 0, y: 0, width: VIEWBOX_W, height: VIEWBOX_H, fill: "#080e1a" })
    );

    for (let gx = 40; gx < VIEWBOX_W; gx += 60) {
      this.svg.appendChild(
        svgEl("line", { x1: gx, y1: 0, x2: gx, y2: VIEWBOX_H, stroke: "#132038", "stroke-width": 1 })
      );
    }
    for (let gy = 40; gy < VIEWBOX_H; gy += 60) {
      this.svg.appendChild(
        svgEl("line", { x1: 0, y1: gy, x2: VIEWBOX_W, y2: gy, stroke: "#132038", "stroke-width": 1 })
      );
    }

    // River / coastal hazard backdrop graphic
    this.svg.appendChild(
      svgEl("path", {
        d: "M 420 0 C 445 120, 445 250, 520 430",
        fill: "none",
        stroke: "#0f2942",
        "stroke-width": 28,
        "stroke-linecap": "round",
      })
    );

    // Base corridor edges
    for (const edge of state.edges) {
      const a = nodeById[edge.from];
      const b = nodeById[edge.to];
      if (!a || !b) continue;
      this.svg.appendChild(
        svgEl("line", {
          x1: a.x,
          y1: a.y,
          x2: b.x,
          y2: b.y,
          stroke: edge.blocked ? "#ef4444" : "#334155",
          "stroke-width": edge.blocked ? 3.5 : 2.5,
          "stroke-dasharray": edge.blocked ? "6 5" : "none",
        })
      );

      if (edge.blocked) {
        const label = svgEl("text", {
          x: (a.x + b.x) / 2,
          y: (a.y + b.y) / 2 - 6,
          fill: "#fca5a5",
          "font-size": 10,
          "font-weight": 700,
          "text-anchor": "middle",
        });
        label.textContent = "FLOOD BLOCKED";
        this.svg.appendChild(label);
      }
    }

    // Active safe / rerouted order routes
    for (const order of state.orders) {
      if (!order.route_path || order.route_path.length < 2) continue;
      if (order.status !== "dispatched" && order.status !== "rerouted") continue;

      const points = order.route_path
        .map((nid) => nodeById[nid])
        .filter(Boolean)
        .map((n) => `${n.x},${n.y}`)
        .join(" ");

      const isRerouted = order.status === "rerouted";
      this.svg.appendChild(
        svgEl("polyline", {
          points,
          fill: "none",
          stroke: isRerouted ? "#f59e0b" : "#22d3ee",
          "stroke-width": 4.5,
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
          "stroke-dasharray": isRerouted ? "10 5" : "none",
        })
      );
    }

    // Nodes + keyboard-accessible overlay buttons
    for (const node of state.nodes) {
      const isSelected = node.id === selectedZoneId;
      let fill = "#10b981";
      if (node.kind === "supplier") fill = "#38bdf8";
      if (node.kind === "junction") fill = "#94a3b8";
      if (node.blocked) fill = "#ef4444";

      if (node.blocked) {
        this.svg.appendChild(
          svgEl("circle", {
            cx: node.x,
            cy: node.y,
            r: 23,
            fill: "rgba(239, 68, 68, 0.22)",
            stroke: "#ef4444",
            "stroke-width": 1.5,
          })
        );
      }

      this.svg.appendChild(
        svgEl("circle", {
          cx: node.x,
          cy: node.y,
          r: isSelected ? 15 : 12,
          fill,
          stroke: isSelected ? "#fde047" : "#0f172a",
          "stroke-width": isSelected ? 3.5 : 2.5,
        })
      );

      const title = svgEl("text", {
        x: node.x,
        y: node.y + 27,
        fill: "#f8fafc",
        "font-size": 11.5,
        "font-weight": 600,
        "text-anchor": "middle",
      });
      title.textContent = node.name;
      this.svg.appendChild(title);

      const riskTag = svgEl("text", {
        x: node.x,
        y: node.y - 18,
        fill: node.risk_score >= 60 ? "#fca5a5" : "#cbd5e1",
        "font-size": 10,
        "text-anchor": "middle",
      });
      riskTag.textContent = node.blocked ? "BLOCKED" : `Risk ${node.risk_score}`;
      this.svg.appendChild(riskTag);

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "map-node-btn";
      btn.style.left = `${(node.x / VIEWBOX_W) * 100}%`;
      btn.style.top = `${(node.y / VIEWBOX_H) * 100}%`;
      btn.setAttribute(
        "aria-label",
        `${node.name}, ${node.kind.replace("_", " ")}, risk score ${node.risk_score}${
          node.blocked ? ", blocked by hazard" : ""
        }`
      );
      btn.addEventListener("click", () => this.onSelectZone(node.id));
      this.overlay.appendChild(btn);
    }
  }

  /**
   * Render Live Street Map using OpenStreetMap + Leaflet (keyless) or Google Maps if configured.
   * @param {import("./types.js").CoordinationState} state
   * @param {HTMLElement} canvasEl
   * @param {HTMLElement} fallbackNoticeEl
   */
  async renderStreetMap(state, canvasEl, fallbackNoticeEl) {
    const services = state.services;
    if (services?.map_tile_provider === "google" && services.google_maps_api_key) {
      await this._renderGoogleMap(state, canvasEl, fallbackNoticeEl, services);
      return;
    }
    await this._renderLeafletOsm(state, canvasEl, fallbackNoticeEl);
  }

  /**
   * Keyless OpenStreetMap + Leaflet live view.
   * @param {import("./types.js").CoordinationState} state
   * @param {HTMLElement} canvasEl
   * @param {HTMLElement} fallbackNoticeEl
   */
  async _renderLeafletOsm(state, canvasEl, fallbackNoticeEl) {
    const loaded = await this._ensureLeafletLoaded();
    const L = /** @type {any} */ (window).L;
    if (!loaded || !L) {
      canvasEl.classList.add("hidden");
      fallbackNoticeEl.classList.remove("hidden");
      return;
    }

    fallbackNoticeEl.classList.add("hidden");
    canvasEl.classList.remove("hidden");

    if (!this.leafletMap) {
      this.leafletMap = L.map(canvasEl).setView([37.785, -122.425], 12);
      L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
        attribution: "&copy; OpenStreetMap contributors &copy; CARTO",
        maxZoom: 19,
      }).addTo(this.leafletMap);
      this.leafletLayerGroup = L.layerGroup().addTo(this.leafletMap);
    } else {
      this.leafletMap.invalidateSize();
    }

    this.leafletLayerGroup.clearLayers();

    /** @type {Record<string, import("./types.js").ZoneNode>} */
    const nodeById = {};
    for (const node of state.nodes) {
      nodeById[node.id] = node;
    }

    // Draw corridor edges
    for (const edge of state.edges) {
      const a = nodeById[edge.from];
      const b = nodeById[edge.to];
      if (!a || !b) continue;
      L.polyline(
        [
          [a.lat, a.lng],
          [b.lat, b.lng],
        ],
        {
          color: edge.blocked ? "#ef4444" : "#475569",
          weight: edge.blocked ? 4 : 2.5,
          dashArray: edge.blocked ? "6 6" : undefined,
        }
      ).addTo(this.leafletLayerGroup);
    }

    // Draw active routes
    for (const order of state.orders) {
      if (!order.route_path || order.route_path.length < 2) continue;
      if (order.status !== "dispatched" && order.status !== "rerouted") continue;
      const latlngs = order.route_path
        .map((id) => nodeById[id])
        .filter(Boolean)
        .map((n) => [n.lat, n.lng]);

      L.polyline(latlngs, {
        color: order.status === "rerouted" ? "#f59e0b" : "#22d3ee",
        weight: 5,
        dashArray: order.status === "rerouted" ? "10 6" : undefined,
      }).addTo(this.leafletLayerGroup);
    }

    // Draw zone markers
    for (const node of state.nodes) {
      let color = "#10b981";
      if (node.kind === "supplier") color = "#38bdf8";
      if (node.kind === "junction") color = "#94a3b8";
      if (node.blocked) color = "#ef4444";

      const marker = L.circleMarker([node.lat, node.lng], {
        radius: 9,
        color: "#0f172a",
        weight: 2,
        fillColor: color,
        fillOpacity: 0.95,
      }).addTo(this.leafletLayerGroup);
      marker.bindTooltip(`${node.name} (Risk ${node.risk_score}${node.blocked ? " · BLOCKED" : ""})`);
      marker.on("click", () => this.onSelectZone(node.id));
    }
  }

  /**
   * Optional Google Maps JS API renderer when GOOGLE_MAPS_API_KEY is explicitly configured.
   * @param {import("./types.js").CoordinationState} state
   * @param {HTMLElement} canvasEl
   * @param {HTMLElement} fallbackNoticeEl
   * @param {import("./types.js").ServiceModes} services
   */
  async _renderGoogleMap(state, canvasEl, fallbackNoticeEl, services) {
    fallbackNoticeEl.classList.add("hidden");
    canvasEl.classList.remove("hidden");

    const loaded = await this._ensureGoogleMapsLoaded(services.google_maps_api_key);
    const gMaps = /** @type {any} */ (window).google?.maps;
    if (!loaded || !gMaps) {
      await this._renderLeafletOsm(state, canvasEl, fallbackNoticeEl);
      return;
    }

    if (!this.googleMap) {
      this.googleMap = new gMaps.Map(canvasEl, {
        center: { lat: 37.785, lng: -122.425 },
        zoom: 12,
        mapId: services.google_maps_map_id || undefined,
      });
    }

    for (const overlay of this.googleOverlays) {
      overlay.setMap(null);
    }
    this.googleOverlays = [];

    /** @type {Record<string, import("./types.js").ZoneNode>} */
    const nodeById = {};
    for (const node of state.nodes) {
      nodeById[node.id] = node;
      const marker = new gMaps.Marker({
        position: { lat: node.lat, lng: node.lng },
        map: this.googleMap,
        title: `${node.name} (Risk ${node.risk_score})`,
      });
      marker.addListener("click", () => this.onSelectZone(node.id));
      this.googleOverlays.push(marker);
    }

    for (const order of state.orders) {
      if (!order.route_path || order.route_path.length < 2) continue;
      if (order.status !== "dispatched" && order.status !== "rerouted") continue;
      const pathCoords = order.route_path
        .map((id) => nodeById[id])
        .filter(Boolean)
        .map((n) => ({ lat: n.lat, lng: n.lng }));

      const polyline = new gMaps.Polyline({
        path: pathCoords,
        geodesic: true,
        strokeColor: order.status === "rerouted" ? "#f59e0b" : "#22d3ee",
        strokeOpacity: 0.95,
        strokeWeight: 5,
        map: this.googleMap,
      });
      this.googleOverlays.push(polyline);
    }
  }

  /** @returns {Promise<boolean>} */
  _ensureLeafletLoaded() {
    if (this.leafletLoaded && /** @type {any} */ (window).L) {
      return Promise.resolve(true);
    }
    return new Promise((resolve) => {
      if (!document.getElementById("leaflet-css")) {
        const css = document.createElement("link");
        css.id = "leaflet-css";
        css.rel = "stylesheet";
        css.href = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css";
        document.head.appendChild(css);
      }
      const script = document.createElement("script");
      script.src = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js";
      script.async = true;
      script.onload = () => {
        this.leafletLoaded = true;
        resolve(true);
      };
      script.onerror = () => resolve(false);
      document.head.appendChild(script);
    });
  }

  /**
   * @param {string} apiKey
   * @returns {Promise<boolean>}
   */
  _ensureGoogleMapsLoaded(apiKey) {
    if (this.googleScriptLoaded && /** @type {any} */ (window).google?.maps) {
      return Promise.resolve(true);
    }
    return new Promise((resolve) => {
      const script = document.createElement("script");
      script.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(apiKey)}`;
      script.async = true;
      script.defer = true;
      script.onload = () => {
        this.googleScriptLoaded = true;
        resolve(true);
      };
      script.onerror = () => resolve(false);
      document.head.appendChild(script);
    });
  }
}
