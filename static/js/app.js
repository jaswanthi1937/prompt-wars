// @ts-check
import {
  createReliefOrder,
  fetchState,
  generateBriefing,
  resetScenario,
  simulateDisruption,
  updateOrderPriority,
} from "./api.js";
import { TacticalMapRenderer } from "./mapRenderer.js";

/** @type {import("./types.js").CoordinationState | null} */
let currentState = null;
/** @type {string | null} */
let selectedZoneId = "zone-south";
/** @type {"svg" | "street"} */
let mapMode = "svg";

const elements = {
  scenarioPill: /** @type {HTMLElement} */ (document.getElementById("scenario-pill")),
  alertBanner: /** @type {HTMLElement} */ (document.getElementById("alert-banner")),
  kpiHazards: /** @type {HTMLElement} */ (document.getElementById("kpi-hazards")),
  kpiCorridors: /** @type {HTMLElement} */ (document.getElementById("kpi-corridors")),
  kpiDispatches: /** @type {HTMLElement} */ (document.getElementById("kpi-dispatches")),
  kpiRerouted: /** @type {HTMLElement} */ (document.getElementById("kpi-rerouted")),
  kpiFleet: /** @type {HTMLElement} */ (document.getElementById("kpi-fleet")),
  kpiServices: /** @type {HTMLElement} */ (document.getElementById("kpi-services")),
  mapSvg: /** @type {SVGSVGElement} */ (/** @type {unknown} */ (document.getElementById("tactical-map-svg"))),
  mapNodeButtons: /** @type {HTMLElement} */ (document.getElementById("map-node-buttons")),
  tacticalContainer: /** @type {HTMLElement} */ (document.getElementById("tactical-map-container")),
  streetContainer: /** @type {HTMLElement} */ (document.getElementById("street-map-container")),
  streetCanvas: /** @type {HTMLElement} */ (document.getElementById("street-map-canvas")),
  streetFallbackMsg: /** @type {HTMLElement} */ (document.getElementById("street-map-fallback-msg")),
  zoneInspector: /** @type {HTMLElement} */ (document.getElementById("selected-zone-card")),
  briefingOutput: /** @type {HTMLElement} */ (document.getElementById("briefing-output")),
  briefingBadge: /** @type {HTMLElement} */ (document.getElementById("briefing-provider-badge")),
  agentFeedList: /** @type {HTMLElement} */ (document.getElementById("agent-feed-list")),
  ordersList: /** @type {HTMLElement} */ (document.getElementById("orders-list")),
  fleetList: /** @type {HTMLElement} */ (document.getElementById("fleet-list")),
  suppliersList: /** @type {HTMLElement} */ (document.getElementById("suppliers-list")),
  hazardsList: /** @type {HTMLElement} */ (document.getElementById("hazards-list")),
  orderForm: /** @type {HTMLFormElement} */ (document.getElementById("order-form")),
  formFeedback: /** @type {HTMLElement} */ (document.getElementById("form-feedback")),
  btnSimulate: /** @type {HTMLButtonElement} */ (document.getElementById("btn-simulate-disruption")),
  btnBriefing: /** @type {HTMLButtonElement} */ (document.getElementById("btn-ai-briefing")),
  btnReset: /** @type {HTMLButtonElement} */ (document.getElementById("btn-reset-sim")),
  btnMapSvg: /** @type {HTMLButtonElement} */ (document.getElementById("btn-map-svg")),
  btnMapStreet: /** @type {HTMLButtonElement} */ (document.getElementById("btn-map-street")),
};

const mapRenderer = new TacticalMapRenderer(
  elements.mapSvg,
  elements.mapNodeButtons,
  (zoneId) => {
    selectedZoneId = zoneId;
    renderZoneInspector();
    if (currentState) {
      mapRenderer.renderSvg(currentState, selectedZoneId);
    }
  }
);

/**
 * Helper to create an element safely with textContent (prevents XSS).
 * @param {string} tag
 * @param {string} [className]
 * @param {string} [text]
 * @returns {HTMLElement}
 */
function el(tag, className = "", text = "") {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

/** @param {import("./types.js").CoordinationState} state */
function renderState(state) {
  currentState = state;

  // Scenario status pill & emergency banner
  const isDisrupted = Boolean(state.disruption_active);
  elements.scenarioPill.textContent = `Status: ${isDisrupted ? "Flood Disruption Active" : "Monitoring"}`;
  elements.scenarioPill.className = `status-pill ${isDisrupted ? "status-disrupted" : "status-monitoring"}`;

  if (isDisrupted) {
    elements.alertBanner.textContent =
      "EMERGENCY DISRUPTION ACTIVE: Multi-agent mesh has closed flooded corridors and re-routed impacted convoys.";
    elements.alertBanner.classList.remove("hidden");
  } else {
    elements.alertBanner.textContent = "";
    elements.alertBanner.classList.add("hidden");
  }

  // KPI metrics
  const m = state.metrics;
  elements.kpiHazards.textContent = String(m.active_hazards ?? 0);
  elements.kpiCorridors.textContent = String(m.blocked_corridors ?? 0);
  elements.kpiDispatches.textContent = String(m.active_dispatches ?? 0);
  elements.kpiRerouted.textContent = String(m.rerouted_orders ?? 0);
  elements.kpiFleet.textContent = `${m.available_vehicles ?? 0}/${m.total_vehicles ?? 0}`;

  const svc = state.services;
  const geminiLabel = svc?.gemini_mode === "live" ? "Gemini Live" : "Offline AI";
  const tileLabel = svc?.map_tile_provider === "google" ? "Google Maps" : "OSM/Leaflet";
  const routeLabel = svc?.maps_routing_mode || "offline-dijkstra";
  elements.kpiServices.textContent = `${geminiLabel} · ${tileLabel} (${routeLabel})`;

  // Map views
  mapRenderer.renderSvg(state, selectedZoneId);
  if (mapMode === "street") {
    mapRenderer.renderStreetMap(state, elements.streetCanvas, elements.streetFallbackMsg);
  }

  renderZoneInspector();
  renderAgentFeed(state.agent_logs);
  renderOrders(state.orders);
  renderFleet(state.fleet);
  renderSuppliers(state.suppliers);
  renderHazards(state.hazards);
}

function renderZoneInspector() {
  if (!currentState || !selectedZoneId) return;
  const zone = currentState.nodes.find((n) => n.id === selectedZoneId);
  if (!zone) return;

  elements.zoneInspector.replaceChildren();
  const title = el(
    "strong",
    "",
    `${zone.name} (${zone.kind.replace("_", " ").toUpperCase()})`
  );
  const details = el(
    "p",
    "muted",
    `Weather: ${zone.weather} · Risk Score: ${zone.risk_score}/100 · Status: ${
      zone.blocked ? "BLOCKED BY FLOOD" : "OPEN"
    }${zone.population_at_risk ? ` · Population at Risk: ${zone.population_at_risk}` : ""}`
  );
  details.style.margin = "0.25rem 0 0 0";
  elements.zoneInspector.append(title, details);
}

/** @param {import("./types.js").AgentLogEntry[]} logs */
function renderAgentFeed(logs) {
  elements.agentFeedList.replaceChildren();
  for (const log of logs) {
    const li = el("li", `feed-item level-${log.level}`);
    const meta = el("div", "feed-meta");
    meta.append(el("strong", "", `${log.agent} (${log.role})`), el("span", "", log.timestamp));
    const msg = el("div", "", log.message);
    li.append(meta, msg);
    elements.agentFeedList.appendChild(li);
  }
}

/** @param {import("./types.js").ReliefOrder[]} orders */
function renderOrders(orders) {
  elements.ordersList.replaceChildren();
  if (!orders.length) {
    elements.ordersList.appendChild(el("p", "muted", "No relief orders created yet."));
    return;
  }

  for (const order of orders) {
    const card = el("article", "order-card");
    const top = el("div", "card-top");
    top.append(
      el("strong", "", `${order.id} · ${order.quantity}x ${order.item_type.replace("_", " ")}`),
      el(
        "span",
        `badge ${
          order.status === "rerouted"
            ? "badge-warn"
            : order.status === "blocked"
            ? "badge-alert"
            : "badge-success"
        }`,
        order.status.toUpperCase()
      )
    );

    const routeText = order.route_path.length
      ? `${order.route_path.join(" -> ")} (${order.distance_km} km, ETA ${order.eta_min} min)`
      : "No safe route assigned";
    const meta = el(
      "div",
      "muted",
      `Target: ${order.target_zone_name} · Priority: ${order.priority.toUpperCase()} · Vehicle: ${
        order.vehicle_id || "Unassigned"
      }`
    );
    const routeEl = el("div", "", `Route: ${routeText}`);
    const reasonEl = el("div", "muted", order.reasoning);

    const controls = el("div", "order-controls");
    const lbl = el("label", "", "Priority:");
    const selectId = `prio-${order.id}`;
    lbl.setAttribute("for", selectId);

    const select = /** @type {HTMLSelectElement} */ (document.createElement("select"));
    select.id = selectId;
    select.setAttribute("aria-label", `Change priority for order ${order.id}`);
    for (const optVal of ["critical", "high", "standard"]) {
      const opt = document.createElement("option");
      opt.value = optVal;
      opt.textContent = optVal.toUpperCase();
      if (order.priority === optVal) opt.selected = true;
      select.appendChild(opt);
    }
    select.addEventListener("change", async () => {
      try {
        const res = await updateOrderPriority(order.id, /** @type {any} */ (select.value));
        renderState(res.state);
      } catch (err) {
        setFeedback(err instanceof Error ? err.message : "Failed to update priority", "error");
      }
    });

    controls.append(lbl, select);
    card.append(top, meta, routeEl, reasonEl, controls);
    elements.ordersList.appendChild(card);
  }
}

/** @param {import("./types.js").FleetVehicle[]} fleet */
function renderFleet(fleet) {
  elements.fleetList.replaceChildren();
  for (const v of fleet) {
    const card = el("div", "item-card");
    const top = el("div", "card-top");
    top.append(
      el("strong", "", `${v.id} · ${v.callsign}`),
      el(
        "span",
        `badge ${v.status === "available" ? "badge-success" : v.status === "rerouting" ? "badge-warn" : "badge-info"}`,
        v.status.toUpperCase()
      )
    );
    const info = el(
      "div",
      "muted",
      `${v.vehicle_type} · Node: ${v.current_node} · Fuel: ${v.fuel_pct}% · Cap: ${v.capacity_units}${
        v.assigned_order_id ? ` · Order ${v.assigned_order_id} (ETA ${v.eta_min}m)` : ""
      }`
    );
    card.append(top, info);
    elements.fleetList.appendChild(card);
  }
}

/** @param {import("./types.js").SupplierHub[]} suppliers */
function renderSuppliers(suppliers) {
  elements.suppliersList.replaceChildren();
  for (const s of suppliers) {
    const card = el("div", "item-card");
    const top = el("div", "card-top");
    top.append(
      el("strong", "", s.name),
      el("span", `badge ${s.status === "operational" ? "badge-success" : "badge-warn"}`, s.status.toUpperCase())
    );
    const inv = Object.entries(s.inventory)
      .map(([k, val]) => `${k.replace("_", " ")}: ${val}`)
      .join(" · ");
    card.append(top, el("div", "muted", inv));
    elements.suppliersList.appendChild(card);
  }
}

/** @param {import("./types.js").HazardAlert[]} hazards */
function renderHazards(hazards) {
  elements.hazardsList.replaceChildren();
  for (const h of hazards) {
    const card = el("div", "item-card");
    const top = el("div", "card-top");
    top.append(
      el("strong", "", `${h.id} · ${h.title}`),
      el(
        "span",
        `badge ${h.severity === "critical" || h.severity === "high" ? "badge-alert" : "badge-warn"}`,
        h.severity.toUpperCase()
      )
    );
    card.append(top, el("div", "muted", h.description));
    elements.hazardsList.appendChild(card);
  }
}

/**
 * @param {string} message
 * @param {"error" | "success"} kind
 */
function setFeedback(message, kind) {
  elements.formFeedback.textContent = message;
  elements.formFeedback.className = `form-feedback ${kind}`;
}

/** @param {"svg" | "street"} mode */
function switchMapMode(mode) {
  mapMode = mode;
  const isSvg = mode === "svg";
  elements.tacticalContainer.classList.toggle("hidden", !isSvg);
  elements.streetContainer.classList.toggle("hidden", isSvg);
  elements.btnMapSvg.classList.toggle("btn-active", isSvg);
  elements.btnMapStreet.classList.toggle("btn-active", !isSvg);
  elements.btnMapSvg.setAttribute("aria-pressed", String(isSvg));
  elements.btnMapStreet.setAttribute("aria-pressed", String(!isSvg));

  if (!isSvg && currentState) {
    mapRenderer.renderStreetMap(currentState, elements.streetCanvas, elements.streetFallbackMsg);
  }
}

function wireEvents() {
  elements.btnMapSvg.addEventListener("click", () => switchMapMode("svg"));
  elements.btnMapStreet.addEventListener("click", () => switchMapMode("street"));

  elements.orderForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const formData = new FormData(elements.orderForm);
    const requester = String(formData.get("requester_name") || "").trim();
    const quantity = Number(formData.get("quantity"));

    if (requester.length < 2) {
      setFeedback("Requester / Post must be at least 2 characters.", "error");
      return;
    }
    if (!Number.isInteger(quantity) || quantity < 1 || quantity > 500) {
      setFeedback("Quantity must be a whole number between 1 and 500.", "error");
      return;
    }

    try {
      const result = await createReliefOrder({
        target_zone_id: String(formData.get("target_zone_id")),
        item_type: String(formData.get("item_type")),
        quantity,
        priority: String(formData.get("priority")),
        requester_name: requester,
        notes: String(formData.get("notes") || "").trim(),
      });
      renderState(result.state);
      setFeedback(`Order ${result.order.id} processed (${result.order.status}).`, "success");
      elements.orderForm.reset();
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Order submission failed", "error");
    }
  });

  elements.btnSimulate.addEventListener("click", async () => {
    elements.btnSimulate.disabled = true;
    try {
      const result = await simulateDisruption({
        zone_id: "junction-b",
        severity: "critical",
        description: "Flash flood surge submerging Rivergate Bridge corridor",
      });
      renderState(result.state);
      elements.btnBriefing.click();
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Simulation trigger failed", "error");
    } finally {
      elements.btnSimulate.disabled = false;
    }
  });

  elements.btnBriefing.addEventListener("click", async () => {
    elements.btnBriefing.disabled = true;
    try {
      const result = await generateBriefing("overall");
      elements.briefingOutput.textContent = result.briefing.summary;
      elements.briefingBadge.textContent = result.briefing.provider;
      renderState(result.state);
    } catch (err) {
      elements.briefingOutput.textContent =
        err instanceof Error ? err.message : "Unable to generate briefing.";
    } finally {
      elements.btnBriefing.disabled = false;
    }
  });

  elements.btnReset.addEventListener("click", async () => {
    elements.btnReset.disabled = true;
    try {
      const result = await resetScenario();
      renderState(result.state);
      elements.briefingOutput.textContent =
        "Scenario reset to baseline. Click 'Generate AI Briefing' for updated synthesis.";
      elements.briefingBadge.textContent = "Standby";
      setFeedback("", "success");
    } finally {
      elements.btnReset.disabled = false;
    }
  });
}

async function init() {
  wireEvents();
  try {
    const state = await fetchState();
    renderState(state);
  } catch (err) {
    elements.alertBanner.textContent =
      err instanceof Error ? `Failed to load operational state: ${err.message}` : "Failed to load state";
    elements.alertBanner.classList.remove("hidden");
  }
}

init();
