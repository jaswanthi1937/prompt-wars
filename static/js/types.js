// @ts-check
/**
 * Shared JSDoc type definitions for the Emergency Relief Coordination UI.
 */

/**
 * @typedef {Object} ZoneNode
 * @property {string} id
 * @property {string} name
 * @property {"supplier" | "junction" | "relief_zone"} kind
 * @property {number} x
 * @property {number} y
 * @property {number} lat
 * @property {number} lng
 * @property {number} risk_score
 * @property {string} weather
 * @property {boolean} blocked
 * @property {number} population_at_risk
 */

/**
 * @typedef {Object} CorridorEdge
 * @property {string} id
 * @property {string} from
 * @property {string} to
 * @property {string} road
 * @property {number} distance_km
 * @property {number} base_time_min
 * @property {boolean} blocked
 */

/**
 * @typedef {Object} ReliefOrder
 * @property {string} id
 * @property {string} created_at
 * @property {string} target_zone_id
 * @property {string} target_zone_name
 * @property {string} item_type
 * @property {number} quantity
 * @property {"critical" | "high" | "standard"} priority
 * @property {string} requester_name
 * @property {string} notes
 * @property {"pending" | "dispatched" | "rerouted" | "blocked" | "delivered"} status
 * @property {string | null} origin_node
 * @property {string | null} supplier_name
 * @property {string | null} vehicle_id
 * @property {string[]} route_path
 * @property {string[]} route_roads
 * @property {number} distance_km
 * @property {number} eta_min
 * @property {string} route_provider
 * @property {string} reasoning
 */

/**
 * @typedef {Object} AgentLogEntry
 * @property {string} id
 * @property {string} timestamp
 * @property {string} agent
 * @property {string} role
 * @property {"info" | "warn" | "alert" | "success"} level
 * @property {string} message
 */

/**
 * @typedef {Object} FleetVehicle
 * @property {string} id
 * @property {string} callsign
 * @property {string} vehicle_type
 * @property {string} current_node
 * @property {number} fuel_pct
 * @property {number} capacity_units
 * @property {string} status
 * @property {number} eta_min
 * @property {string | null} assigned_order_id
 */

/**
 * @typedef {Object} SupplierHub
 * @property {string} id
 * @property {string} name
 * @property {string} node_id
 * @property {string} status
 * @property {Record<string, number>} inventory
 */

/**
 * @typedef {Object} HazardAlert
 * @property {string} id
 * @property {string} node_id
 * @property {string} title
 * @property {string} severity
 * @property {string} description
 * @property {boolean} active
 */

/**
 * @typedef {Object} ServiceModes
 * @property {string} gemini_mode
 * @property {string} maps_routing_mode
 * @property {"osm" | "google"} map_tile_provider
 * @property {boolean} google_maps_js_enabled
 * @property {string} google_maps_api_key
 * @property {string} google_maps_map_id
 */

/**
 * @typedef {Object} CoordinationState
 * @property {string} scenario_status
 * @property {boolean} disruption_active
 * @property {Record<string, number>} metrics
 * @property {ZoneNode[]} nodes
 * @property {CorridorEdge[]} edges
 * @property {SupplierHub[]} suppliers
 * @property {FleetVehicle[]} fleet
 * @property {HazardAlert[]} hazards
 * @property {ReliefOrder[]} orders
 * @property {AgentLogEntry[]} agent_logs
 * @property {ServiceModes} [services]
 */

export {};
