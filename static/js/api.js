// @ts-check
/**
 * Typed REST client for Emergency Relief Multi-Agent Coordination API.
 */

/**
 * Execute a JSON request and throw a descriptive error on non-2xx responses.
 * @param {string} url
 * @param {RequestInit} [options]
 * @returns {Promise<any>}
 */
async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = payload.error || `HTTP ${response.status}`;
    throw new Error(detail);
  }
  return payload;
}

/** @returns {Promise<import("./types.js").CoordinationState>} */
export function fetchState() {
  return requestJson("/api/state");
}

/**
 * @param {{
 *   target_zone_id: string,
 *   item_type: string,
 *   quantity: number,
 *   priority: string,
 *   requester_name: string,
 *   notes: string
 * }} orderPayload
 */
export function createReliefOrder(orderPayload) {
  return requestJson("/api/orders", {
    method: "POST",
    body: JSON.stringify(orderPayload),
  });
}

/**
 * @param {string} orderId
 * @param {"critical" | "high" | "standard"} priority
 */
export function updateOrderPriority(orderId, priority) {
  return requestJson(`/api/orders/${encodeURIComponent(orderId)}/priority`, {
    method: "PATCH",
    body: JSON.stringify({ priority }),
  });
}

/**
 * @param {{ zone_id?: string, severity?: string, description?: string }} [options]
 */
export function simulateDisruption(options = {}) {
  return requestJson("/api/simulate/disruption", {
    method: "POST",
    body: JSON.stringify(options),
  });
}

/**
 * @param {string} [focus]
 */
export function generateBriefing(focus = "overall") {
  return requestJson("/api/agents/summarize", {
    method: "POST",
    body: JSON.stringify({ focus }),
  });
}

export function resetScenario() {
  return requestJson("/api/reset", {
    method: "POST",
    body: JSON.stringify({}),
  });
}
