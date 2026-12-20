import { useEffect, useMemo, useState } from "react";
import { Network, Play, Code2, Table2, Share2, Search, ListTree } from "lucide-react";
import { api } from "../lib/api";
import { useMeta } from "../lib/meta";
import { useSettings } from "../lib/settings";
import { useAsync } from "../lib/useAsync";
import { n0 } from "../lib/format";
import PageHero, { PageBody } from "../components/PageHero";
import BloomGraph from "../components/BloomGraph";
import { Card, CardHeader, Table, Loading, ErrorBox, Field, Select, Badge } from "../components/ui";

const POS = {
  Route: [100, 110], Airport: [660, 110], Leg: [380, 200], Waypoint: [890, 250],
  Aircraft: [100, 360], Regulation: [380, 380], Airspace: [660, 330],
  Constraint: [380, 530], WeatherZone: [660, 530], WeatherScenario: [890, 530],
};
const COLORS = {
  Aircraft: "#1662f5", Airport: "#1662f5", Route: "#16a34a", Leg: "#16a34a", Regulation: "#dc2626",
  Constraint: "#dc2626", WeatherZone: "#ff6a3d", WeatherScenario: "#ff6a3d", Airspace: "#0d1849", Waypoint: "#64748b",
};

function SchemaDiagram({ schema }) {
  const counts = Object.fromEntries(schema.nodes.map((n) => [n.label, n.count]));
  const edges = useMemo(() => {
    const m = {};
    schema.relationships.forEach((r) => {
      const k = `${r.source}|${r.target}`;
      (m[k] = m[k] || { source: r.source, target: r.target, types: [] }).types.push(r.type);
    });
    return Object.values(m);
  }, [schema]);
  return (
    <svg viewBox="0 0 990 590" className="h-auto w-full">
      <defs>
        <marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="#8ebcff" />
        </marker>
      </defs>
      {edges.map((e) => {
        const [x1, y1] = POS[e.source], [x2, y2] = POS[e.target];
        const label = [...new Set(e.types)].join(" / ");
        if (e.source === e.target) {
          return (
            <g key={label + e.source}>
              <path d={`M${x1 - 20} ${y1 - 26} C ${x1 - 60} ${y1 - 90}, ${x1 + 60} ${y1 - 90}, ${x1 + 20} ${y1 - 26}`} stroke="#8ebcff" strokeWidth="1.6" fill="none" markerEnd="url(#arr)" />
              <text x={x1} y={y1 - 78} textAnchor="middle" fontSize="10" fill="#14215a">{label}</text>
            </g>
          );
        }
        const dx = x2 - x1, dy = y2 - y1, L = Math.hypot(dx, dy), ox = (dx / L) * 62, oy = (dy / L) * 30;
        return (
          <g key={label + e.source + e.target}>
            <line x1={x1 + ox} y1={y1 + oy} x2={x2 - ox} y2={y2 - oy} stroke="#8ebcff" strokeWidth="1.6" markerEnd="url(#arr)" />
            <text x={(x1 + x2) / 2} y={(y1 + y2) / 2 - 5} textAnchor="middle" fontSize="10" fill="#14215a" style={{ paintOrder: "stroke", stroke: "#fff", strokeWidth: 4 }}>{label}</text>
          </g>
        );
      })}
      {Object.entries(POS).map(([lbl, [x, y]]) => (
        <g key={lbl}>
          <rect x={x - 62} y={y - 26} width="124" height="52" rx="18" fill="#fff" stroke={COLORS[lbl]} strokeWidth="2" style={{ filter: "drop-shadow(0 6px 10px rgba(15,79,224,0.12))" }} />
          <text x={x} y={y - 3} textAnchor="middle" fontSize="13" fontWeight="600" fill="#08113a">{lbl}</text>
          <text x={x} y={y + 14} textAnchor="middle" fontSize="11" fill={COLORS[lbl]}>{n0(counts[lbl])} nœuds</text>
        </g>
      ))}
    </svg>
  );
}

export default function Graph() {
  const { meta } = useMeta();
  const { settings } = useSettings();
  const schema = useAsync(() => api.schema(), []);
  const catalogue = useAsync(() => api.queries(), []);
  const [name, setName] = useState("route_constraints");
  const [params, setParams] = useState({ ac: "A359", icao: "LFPO", fl: 350, rid: "VOL_CDG_DXB" });
  const [filter, setFilter] = useState("");
  const [res, setRes] = useState({ loading: false, data: null, error: null });
  const q = catalogue.data?.find((x) => x.name === name);

  const run = async () => {
    setRes({ loading: true, data: null, error: null });
    try {
      const data = await api.query(name, { ...params, season: settings.season, disabled: settings.disabled });
      setRes({ loading: false, data, error: null });
    } catch (error) { setRes({ loading: false, data: null, error }); }
  };
  useEffect(() => { if (q) run(); }, [name, q]); // eslint-disable-line react-hooks/exhaustive-deps

  const groups = useMemo(() => {
    const g = {};
    (catalogue.data || []).filter((x) => `${x.name} ${x.description}`.toLowerCase().includes(filter.toLowerCase()))
      .forEach((x) => (g[x.category] = g[x.category] || []).push(x));
    return g;
  }, [catalogue.data, filter]);

  return (
    <>
      <PageHero icon={Network} eyebrow="Données et relations" title="Graphe de connaissances"
        subtitle="Avions, aéroports, itinéraires, tronçons, zones météo, réglementations et contraintes associées, reliés explicitement. Les requêtes Cypher alimentent les solveurs et le tableau de bord." />
      <PageBody>
        <BloomGraph />

        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader icon={Share2} title="Schéma du graphe" subtitle="Types de nœuds, nombre d'instances et relations" />
            <div className="p-4">{schema.data ? <SchemaDiagram schema={schema.data} /> : <Loading label="Lecture du schéma" />}</div>
          </Card>
          <Card>
            <CardHeader icon={ListTree} title="Relations" subtitle="Nombre de relations par type" />
            <Table maxHeight={520} rows={schema.data?.relationships || []} columns={[
              { key: "type", label: "Type", render: (v) => <span className="font-semibold">{v}</span> },
              { key: "source", label: "De" }, { key: "target", label: "Vers" },
              { key: "count", label: "Nombre", align: "right", render: n0 },
            ]} />
          </Card>
        </div>

        <Card>
          <CardHeader icon={Code2} title="Explorateur de requêtes Cypher" subtitle={`${catalogue.data?.length || 0} requêtes du catalogue (lecture seule)`} />
          <div className="grid lg:grid-cols-3">
            <div className="border-b border-sky-50 p-4 lg:border-b-0 lg:border-r">
              <div className="relative mb-3">
                <Search size={15} className="absolute left-3 top-2.5 text-navy-700/40" />
                <input className="input pl-9" placeholder="Filtrer…" value={filter} onChange={(e) => setFilter(e.target.value)} />
              </div>
              <div className="max-h-[560px] space-y-4 overflow-y-auto pr-1">
                {Object.entries(groups).map(([cat, items]) => (
                  <div key={cat}>
                    <p className="label">{cat}</p>
                    <div className="space-y-1">
                      {items.map((x) => (
                        <button key={x.name} onClick={() => setName(x.name)}
                          className={`w-full rounded-xl px-3 py-2 text-left text-sm transition ${x.name === name ? "bg-zinc-100 font-medium text-zinc-900" : "text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900"}`}>
                          {x.description}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
            <div className="space-y-4 p-4 lg:col-span-2">
              {q && (
                <>
                  <div className="flex flex-wrap items-end gap-3">
                    {q.params.includes("ac") && <div className="w-40"><Field label="Avion ($ac)"><Select value={params.ac} onChange={(v) => setParams({ ...params, ac: v })} options={(meta?.aircraft || []).map((a) => ({ value: a.code, label: a.code }))} /></Field></div>}
                    {q.params.includes("icao") && <div className="w-40"><Field label="Aéroport ($icao)"><input className="input" value={params.icao} onChange={(e) => setParams({ ...params, icao: e.target.value.toUpperCase() })} /></Field></div>}
                    {q.params.includes("fl") && <div className="w-32"><Field label="FL ($fl)"><Select value={params.fl} onChange={(v) => setParams({ ...params, fl: Number(v) })} options={[330, 350, 370, 390].map((f) => ({ value: f, label: `FL${f}` }))} /></Field></div>}
                    {q.params.includes("rid") && <div className="w-72"><Field label="Itinéraire ($rid)"><Select value={params.rid} onChange={(v) => setParams({ ...params, rid: v })} options={(meta?.itineraries || []).map((r) => ({ value: r.id, label: r.name }))} /></Field></div>}
                    {q.params.includes("season") && <Badge>$season = {settings.season}</Badge>}
                    <button className="btn-primary" onClick={run}><Play size={15} />Exécuter</button>
                  </div>
                  <pre className="max-h-64 overflow-auto rounded-lg border border-zinc-200 bg-zinc-50 p-4 font-mono text-xs leading-relaxed text-zinc-800">{q.cypher}</pre>
                </>
              )}
              <ErrorBox error={res.error} />
              {res.loading && <Loading label="Exécution" />}
              {res.data && (
                <div className="rounded-2xl border border-sky-50">
                  <div className="flex items-center gap-2 border-b border-sky-50 px-4 py-2 text-xs text-navy-700/60"><Table2 size={14} />{n0(res.data.total)} ligne(s)</div>
                  <Table maxHeight={400} rows={res.data.rows}
                    columns={res.data.columns.map((c) => ({ key: c, label: c, render: (v) => (Array.isArray(v) ? v.join(", ") : typeof v === "boolean" ? (v ? "oui" : "non") : typeof v === "number" ? (Number.isInteger(v) ? n0(v) : v.toFixed(2)) : v ?? "—") }))} />
                </div>
              )}
            </div>
          </div>
        </Card>
      </PageBody>
    </>
  );
}
