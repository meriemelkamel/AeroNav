import { useEffect, useMemo, useState } from "react";
import { Maximize2, Minimize2 } from "lucide-react";
import L from "leaflet";
import { MapContainer, GeoJSON, Pane, Polygon, Polyline, CircleMarker, Marker, Tooltip, LayersControl, LayerGroup, useMap, useMapEvents } from "react-leaflet";
import { feature } from "topojson-client";
import countries50m from "world-atlas/countries-50m.json";
import "leaflet/dist/leaflet.css";
import { SEV_COLORS } from "../lib/format";

// Fond de carte vectoriel embarqué : pays Natural Earth 1:50m (domaine public) via world-atlas.
// Aucun serveur de tuiles : pas de filigrane, pas de clé d'API, fonctionne hors ligne.
const COUNTRIES = feature(countries50m, countries50m.objects.countries);
const OCEAN = "#e8f0fb";
const countryStyle = { color: "#c3cfdf", weight: 0.8, fillColor: "#f8fafc", fillOpacity: 1 };
const GRATICULE = [
  ...Array.from({ length: 17 }, (_, i) => -80 + i * 10).map((lat) => [[lat, -180], [lat, 180]]),
  ...Array.from({ length: 37 }, (_, i) => -180 + i * 10).map((lon) => [[-85, lon], [85, lon]]),
];
// Étiquettes (zone d'étude) : [nom, lat, lon, zoom minimal, mer/océan ?]
const LABELS = [
  ["Océan Atlantique", 38, -42, 2, true], ["Mer Méditerranée", 35.3, 18.5, 4, true], ["Mer Noire", 43.2, 34.5, 4, true],
  ["Mer du Nord", 56, 3, 5, true], ["Mer Rouge", 20.5, 38.6, 5, true], ["Golfe Persique", 27, 51.3, 5, true], ["Mer Caspienne", 42, 50.7, 5, true],
  ["CANADA", 56, -100, 2], ["ÉTATS-UNIS", 39, -98, 2], ["GROENLAND", 72, -41, 3], ["ISLANDE", 64.9, -18.6, 4],
  ["FRANCE", 46.6, 2.4, 4], ["ESPAGNE", 40.2, -3.6, 4], ["PORTUGAL", 39.6, -8.1, 5], ["ROYAUME-UNI", 53.2, -1.8, 4],
  ["IRLANDE", 53.2, -8.1, 5], ["ALLEMAGNE", 51.1, 10.4, 4], ["ITALIE", 42.8, 12.6, 4], ["POLOGNE", 52.1, 19.4, 5],
  ["NORVÈGE", 61.5, 9, 4], ["SUÈDE", 62.5, 16, 4], ["FINLANDE", 63, 26.5, 5], ["UKRAINE", 49, 31.5, 4],
  ["BIÉLORUSSIE", 53.6, 28, 5], ["RUSSIE", 58, 45, 3], ["ROUMANIE", 45.9, 24.9, 5], ["GRÈCE", 39.3, 22, 5],
  ["TURQUIE", 39, 35, 4], ["SYRIE", 35, 38.5, 5], ["IRAK", 33, 43.7, 5], ["IRAN", 32.5, 54, 4],
  ["ARABIE SAOUDITE", 24, 45, 4], ["ÉGYPTE", 26.5, 29.8, 4], ["LIBYE", 27, 17.5, 4], ["ALGÉRIE", 28, 2.6, 4],
  ["TUNISIE", 34, 9.5, 5], ["MAROC", 31.8, -6.8, 4], ["MALI", 17.5, -2.5, 4], ["NIGER", 17.5, 9.5, 4], ["SOUDAN", 16, 30, 4],
  ["OMAN", 21, 57, 5], ["É.A.U.", 23.6, 54.3, 6], ["KAZAKHSTAN", 48, 67, 4],
];
const labelIcon = (name, sea) =>
  L.divIcon({
    className: "map-label",
    html: `<span style="white-space:nowrap;transform:translate(-50%,-50%);display:inline-block;font:${sea ? "italic 500 11px" : "600 10px"} Inter,sans-serif;letter-spacing:${sea ? ".02em" : ".14em"};color:${sea ? "#7b9cc8" : "#8a97ab"}">${name}</span>`,
    iconSize: [0, 0],
  });

function Basemap() {
  const map = useMap();
  const [zoom, setZoom] = useState(map.getZoom());
  useMapEvents({ zoomend: () => setZoom(map.getZoom()) });
  return (
    <>
      <Pane name="basemap" style={{ zIndex: 200 }}>
        <GeoJSON data={COUNTRIES} style={countryStyle} interactive={false} />
        {GRATICULE.map((g, i) => (
          <Polyline key={i} positions={g} interactive={false} pathOptions={{ color: "#c9d7ea", weight: 0.6, opacity: 0.7, dashArray: "2 4" }} />
        ))}
      </Pane>
      <Pane name="basemap-labels" style={{ zIndex: 380, pointerEvents: "none" }}>
        {LABELS.filter((l) => zoom >= l[3]).map(([n, lat, lon, , sea]) => (
          <Marker key={n} position={[lat, lon]} icon={labelIcon(n, sea)} interactive={false} pane="basemap-labels" />
        ))}
      </Pane>
    </>
  );
}

// Zone d'étude (Atlantique Nord, Europe, Méditerranée, Moyen-Orient) : cadrage par défaut sans route.
const STUDY_BOUNDS = [[24, -75], [64, 58]];

function FitBounds({ coords }) {
  const map = useMap();
  useEffect(() => {
    if (coords.length > 1) map.fitBounds(L.latLngBounds(coords), { padding: [40, 40], maxZoom: 6 });
    else map.fitBounds(STUDY_BOUNDS, { padding: [10, 10] });
  }, [map, JSON.stringify(coords.slice(0, 2)), coords.length]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

function Resize({ dep }) {
  const map = useMap();
  useEffect(() => { setTimeout(() => map.invalidateSize(), 220); }, [map, dep]);
  return null;
}

function Legend({ layers, routes }) {
  const items = [];
  if (layers) {
    items.push(["#dc2626", "Espace fermé / interdit"], ["#1662f5", "NAT HLA"]);
    items.push([SEV_COLORS[1], "Turbulence faible"], [SEV_COLORS[2], "Turbulence modérée"], [SEV_COLORS[3], "Orages (CB)"]);
  }
  if (!items.length && !routes.length) return null;
  return (
    <div className="glass-light pointer-events-auto absolute bottom-3 left-3 z-[500] max-w-[260px] rounded-2xl px-3 py-2.5 text-[0.6875rem] text-navy-900 shadow-soft">
      {items.map(([c, l]) => (
        <p key={l} className="flex items-center gap-2 py-0.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: c }} />{l}</p>
      ))}
      {routes.slice(0, 6).map((r) => (
        <p key={r.label} className="flex items-center gap-2 py-0.5">
          <span className="h-0.5 w-4 rounded-full" style={{ background: r.color, borderTop: r.dashed ? `2px dashed ${r.color}` : undefined }} />
          <span className="truncate">{r.label.split(" — ")[0]}</span>
        </p>
      ))}
    </div>
  );
}

const numIcon = (n, color) =>
  L.divIcon({
    className: "num-marker",
    html: `<div style="background:${color};color:#fff;width:26px;height:26px;border-radius:999px;display:grid;place-items:center;font:600 12px Inter,sans-serif;border:3px solid #fff;box-shadow:0 4px 12px -4px rgba(13,24,73,.5)">${n}</div>`,
    iconSize: [26, 26],
    iconAnchor: [13, 13],
  });

/**
 * Carte Leaflet : espaces réglementés, zones météo, vent, routes et escales.
 * routes : [{ coords: [[lat, lon]], color, label, dashed, weight }]
 * markers : [{ lat, lon, label, number, color }] ; points : [{ lat, lon, label }]
 */
export default function MapView({ layers, routes = [], markers = [], points = [], height = 520, center = [44, 5], zoom = 4, legend = true }) {
  const fit = useMemo(() => routes.flatMap((r) => r.coords).concat(markers.map((m) => [m.lat, m.lon])), [routes, markers]);
  const [full, setFull] = useState(false);
  useEffect(() => {
    const k = (e) => e.key === "Escape" && setFull(false);
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, []);
  return (
    <div style={full ? undefined : { height }}
      className={full ? "fixed inset-3 z-[1150] overflow-hidden rounded-xl bg-white shadow-2xl ring-1 ring-sky-100" : "relative overflow-hidden rounded-2xl"}>
      <button onClick={() => setFull(!full)} title={full ? "Réduire" : "Plein écran"}
        className="glass-light absolute right-14 top-3 z-[500] grid h-9 w-9 place-items-center rounded-xl text-navy-900 shadow-soft transition hover:bg-white">
        {full ? <Minimize2 size={16} /> : <Maximize2 size={16} />}
      </button>
      {legend && <Legend layers={layers} routes={routes} />}
      <MapContainer center={center} zoom={zoom} minZoom={2} maxZoom={9} style={{ height: "100%", width: "100%", background: OCEAN }}
        scrollWheelZoom attributionControl={false}>
        <Basemap />
        <LayersControl position="topright">
          {layers && (
            <LayersControl.Overlay checked name="Espaces aériens réglementés">
              <LayerGroup>
                {layers.airspaces.map((a) => (
                  <Polygon key={a.id} positions={a.coords}
                    pathOptions={{
                      color: !a.active ? "#94a3b8" : a.type === "ESPACE_A_EXIGENCES" ? "#1662f5" : "#dc2626",
                      weight: 1, fillOpacity: a.type === "ESPACE_A_EXIGENCES" ? 0.05 : 0.16,
                    }}>
                    <Tooltip sticky>{a.name}<br />{a.regulations.join(", ")}{!a.active && " (désactivé)"}</Tooltip>
                  </Polygon>
                ))}
              </LayerGroup>
            </LayersControl.Overlay>
          )}
          {layers && (
            <LayersControl.Overlay checked name="Zones météo">
              <LayerGroup>
                {layers.weather_zones.map((z) => (
                  <Polygon key={z.id} positions={z.coords}
                    pathOptions={{ color: SEV_COLORS[z.severity], weight: 2, dashArray: "5 5", fillOpacity: 0.32 }}>
                    <Tooltip sticky>
                      <b>{z.type.replaceAll("_", " ")}</b> — sévérité {z.severity}<br />FL{z.fl_min}–FL{z.fl_max}<br />{z.description}
                    </Tooltip>
                  </Polygon>
                ))}
              </LayerGroup>
            </LayersControl.Overlay>
          )}
          {layers?.wind?.length > 0 && (
            <LayersControl.Overlay checked name="Vent au niveau de vol">
              <LayerGroup>
                {layers.wind.filter((w) => w.speed >= 40).map((w, i) => {
                  const k = 0.1 * (w.speed / 60);
                  const end = [w.lat + (k * w.v) / w.speed, w.lon + (k * w.u) / w.speed / Math.cos((w.lat * Math.PI) / 180)];
                  return (
                    <Polyline key={i} positions={[[w.lat, w.lon], end]}
                      pathOptions={{ color: w.speed > 100 ? "#163c8e" : "#5998ff", weight: 1 + w.speed / 60, opacity: 0.55 }}>
                      <Tooltip>{Math.round(w.speed)} kt</Tooltip>
                    </Polyline>
                  );
                })}
              </LayerGroup>
            </LayersControl.Overlay>
          )}
        </LayersControl>
        {points.map((p, i) => (
          <CircleMarker key={`p${i}`} center={[p.lat, p.lon]} radius={3} pathOptions={{ color: "#1662f5", weight: 1, fillOpacity: 0.7 }}>
            <Tooltip>{p.label}</Tooltip>
          </CircleMarker>
        ))}
        {routes.map((r, i) => (
          <Polyline key={`r${i}-${r.label}`} positions={r.coords}
            pathOptions={{ color: r.color, weight: r.weight || (r.dashed ? 2.5 : 4), dashArray: r.dashed ? "8 8" : undefined, opacity: 0.9 }}>
            <Tooltip sticky>{r.label}</Tooltip>
          </Polyline>
        ))}
        {markers.map((m, i) =>
          m.number !== undefined ? (
            <Marker key={`m${i}`} position={[m.lat, m.lon]} icon={numIcon(m.number, m.color || "#0d1849")}>
              <Tooltip>{m.label}</Tooltip>
            </Marker>
          ) : (
            <CircleMarker key={`m${i}`} center={[m.lat, m.lon]} radius={7} pathOptions={{ color: "#fff", weight: 3, fillColor: m.color || "#0d1849", fillOpacity: 1 }}>
              <Tooltip permanent direction="top" offset={[0, -6]}>{m.label}</Tooltip>
            </CircleMarker>
          ),
        )}
        <FitBounds coords={fit} />
        <Resize dep={full} />
      </MapContainer>
    </div>
  );
}
