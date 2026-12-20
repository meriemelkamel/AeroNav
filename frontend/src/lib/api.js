// Client de l'API FastAPI (proxy /api en développement et en production).
async function request(method, url, body) {
  const res = await fetch(`/api${url}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Erreur ${res.status}`);
  return data;
}

export const api = {
  health: () => request("GET", "/health"),
  meta: () => request("GET", "/meta"),
  aircraft: () => request("GET", "/aircraft"),
  aircraftDetail: (code) => request("GET", `/aircraft/${code}`),
  airports: (aircraft) => request("GET", `/airports${aircraft ? `?aircraft=${aircraft}` : ""}`),
  layers: (season, fl, disabled = []) =>
    request("GET", `/map/layers?season=${season}&fl=${fl}${disabled.map((d) => `&disabled=${d}`).join("")}`),
  itineraries: () => request("GET", "/itineraries"),
  itinerary: (id) => request("GET", `/itineraries/${id}`),
  optimizeFlight: (body) => request("POST", "/optimize/flight", body),
  saveFlight: (body) => request("POST", "/optimize/flight/save", body),
  sweep: (body) => request("POST", "/optimize/sweep", body),
  rotation: (body) => request("POST", "/optimize/rotation", body),
  circuit: (body) => request("POST", "/optimize/circuit", body),
  schema: () => request("GET", "/graph/schema"),
  queries: () => request("GET", "/graph/queries"),
  query: (name, params) => request("POST", "/graph/query", { name, params }),
  graphPresets: () => request("GET", "/graph/presets"),
  graphSearch: (q = "", label = "") =>
    request("GET", `/graph/search?q=${encodeURIComponent(q)}${label ? `&label=${encodeURIComponent(label)}` : ""}`),
  graphExplore: ({ nodeId, label, key, depth = 2, limit = 75, includeWaypoints = false } = {}) => {
    const p = new URLSearchParams({ depth: String(depth), limit: String(limit), include_waypoints: String(includeWaypoints) });
    if (nodeId) p.set("node_id", nodeId);
    if (label) p.set("label", label);
    if (key) p.set("key", key);
    return request("GET", `/graph/explore?${p.toString()}`);
  },
  graphExpand: (nodeId, { limit = 35, includeWaypoints = false } = {}) =>
    request("GET", `/graph/expand?node_id=${encodeURIComponent(nodeId)}&limit=${limit}&include_waypoints=${includeWaypoints}`),
  validation: (season) => request("GET", `/validation?season=${season}`),
};
