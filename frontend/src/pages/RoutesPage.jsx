import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useToast } from "../lib/toast";
import {
  Route as RouteIcon, Play, Save, Plane, Fuel, Leaf, Timer, Euro, AlertTriangle, ListChecks, Wind, Target,
  Layers, Ban, CheckCircle2, Sparkles, Gauge,
} from "lucide-react";
import { ResponsiveContainer, AreaChart, Area, XAxis, YAxis, Tooltip, CartesianGrid, Legend, ScatterChart, Scatter, ZAxis } from "recharts";
import { api } from "../lib/api";
import { useMeta } from "../lib/meta";
import { useSettings } from "../lib/settings";
import { useAsync } from "../lib/useAsync";
import { n0, n1, n2, signed, hm, ROUTE_COLORS } from "../lib/format";
import PageHero, { PageBody } from "../components/PageHero";
import { Card, CardHeader, Stat, Table, Loading, ErrorBox, Badge, Tabs, Field, Select, Segmented, Range, StatusBadge, SeverityBadge, Empty, ChartTooltip } from "../components/ui";
import MapView from "../components/MapView";

const OBJ = [
  { key: "cost_eur", label: "Coût" }, { key: "time_min", label: "Durée" }, { key: "co2_kg", label: "Émissions CO₂" },
  { key: "turbulence_min", label: "Confort" }, { key: "risk_min", label: "Sécurité (orages)" },
];
const FL_COLORS = { 330: "#8ebcff", 350: "#1662f5", 370: "#ff6a3d", 390: "#0d1849" };

export default function RoutesPage() {
  const { meta } = useMeta();
  const { settings } = useSettings();
  const flights = (meta?.itineraries || []).filter((r) => r.type === "VOL");
  const [params] = useSearchParams();
  const toast = useToast();
  const [mode, setMode] = useState("saved");
  const [routeId, setRouteId] = useState(params.get("route") || "VOL_CDG_JFK");
  const [form, setForm] = useState({ aircraft: "A359", origin: "LFPG", dest: "KJFK", fl: 350, mach: "" });
  const [scen, setScen] = useState(["Distance minimale (référence)", "Coût minimal", "Confort passagers"]);
  const [custom, setCustom] = useState({ on: false, cost_eur: 0.4, time_min: 0.2, co2_kg: 0.2, turbulence_min: 0.2, risk_min: 0 });
  const [res, setRes] = useState(null);
  const [state, setState] = useState({ loading: false, error: null, saved: null });
  const [tab, setTab] = useState("alerts");
  const [sel, setSel] = useState(null);
  const [sweep, setSweep] = useState(null);

  const itin = useAsync(() => (mode === "saved" ? api.itinerary(routeId) : Promise.resolve(null)), [mode, routeId]);
  const leg = itin.data?.legs?.[0];
  useEffect(() => {
    if (mode === "saved" && leg) {
      setForm((f) => ({ ...f, aircraft: itin.data.route.aircraft, origin: leg.origin, dest: leg.dest, fl: routeId.includes("DXB") ? 370 : 350, mach: "" }));
    }
  }, [mode, leg, itin.data, routeId]);
  const airports = useAsync(() => api.airports(form.aircraft), [form.aircraft]);
  const layers = useAsync(() => api.layers(settings.season, form.fl, settings.disabled), [settings.season, form.fl, settings.disabled.join()]);
  const aircraft = useAsync(() => api.aircraftDetail(form.aircraft), [form.aircraft]);
  const machs = aircraft.data?.card?.mach_options?.split(";") || [];

  const body = () => ({
    settings, aircraft: form.aircraft, origin: form.origin, dest: form.dest, fl: Number(form.fl),
    mach: form.mach ? Number(form.mach) : null, scenarios: scen,
    custom_weights: custom.on ? Object.fromEntries(OBJ.map((o) => [o.key, custom[o.key]])) : null,
  });
  const run = async () => {
    setState({ loading: true, error: null, saved: null }); setSweep(null);
    try {
      const r = await api.optimizeFlight(body());
      setRes(r); setSel(r.best || Object.keys(r.scenarios || {})[0]);
      setState({ loading: false, error: null, saved: null });
      if (r.feasible) toast("Optimisation terminée", { type: "info", text: `${Object.keys(r.scenarios).length} scénarios, meilleur : ${r.best}` });
    } catch (e) { setState({ loading: false, error: e, saved: null }); }
  };
  const save = async () => {
    try {
      const s = await api.saveFlight({ ...body(), scenario: sel, route_id: mode === "saved" ? routeId : null, leg_id: mode === "saved" ? leg?.leg : null });
      setState((x) => ({ ...x, saved: s }));
      toast("Résultat enregistré", { text: `${s.route_id} — ${s.compliant ? "conforme" : "non conforme"}` });
    } catch (e) { setState((x) => ({ ...x, error: e })); toast("Échec de l'enregistrement", { type: "error", text: e.message }); }
  };
  const runSweep = async () => {
    setSweep({ loading: true });
    try { setSweep(await api.sweep({ settings, aircraft: form.aircraft, origin: form.origin, dest: form.dest })); }
    catch (e) { setSweep({ error: e }); }
  };

  const apOptions = (airports.data || []).map((p) => ({ value: p.icao, label: `${p.icao} · ${p.city || p.name}` }));
  const scenarios = res?.scenarios ? Object.entries(res.scenarios) : [];
  const mapRoutes = useMemo(() => {
    if (!res?.feasible) return [];
    return [
      { coords: res.great_circle.coords, color: "#475569", dashed: true, label: "Orthodromie (sans contraintes)" },
      ...scenarios.map(([n, r], i) => ({ coords: r.coords, color: ROUTE_COLORS[(i + 1) % ROUTE_COLORS.length], label: `${n} — ${n0(r.totals.fuel_kg)} kg, ${hm(r.totals.block_min)}`, weight: n === sel ? 5 : 3 })),
    ];
  }, [res, sel]); // eslint-disable-line react-hooks/exhaustive-deps
  const markers = res?.feasible ? Object.entries(res.airports).map(([k, v]) => ({ lat: v.lat, lon: v.lon, label: k })) : [];
  const cur = res?.scenarios?.[sel];

  return (
    <>
      <PageHero icon={RouteIcon} eyebrow="Modèle 1 — routage météo-optimal" title="Routes et scénarios d'optimisation"
        subtitle="Plus court chemin multi-objectif sous contraintes : les zones interdites, l'ETOPS, le NAT HLA et les orages viennent du graphe Neo4j, le vent du scénario saisonnier." />
      <PageBody>
        <Card className="p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Segmented value={mode} onChange={setMode} options={[{ value: "saved", label: "Vol du graphe", icon: Layers }, { value: "free", label: "Origine-destination libre", icon: Target }]} />
            <button className="btn-flame btn-shine" onClick={run} disabled={state.loading}><Play size={16} />{state.loading ? "Optimisation…" : "Optimiser"}</button>
          </div>
          <div className="mt-5 grid gap-4 md:grid-cols-2 lg:grid-cols-6">
            {mode === "saved" ? (
              <div className="lg:col-span-2"><Field label="Vol (Route)"><Select value={routeId} onChange={setRouteId} options={flights.map((f) => ({ value: f.id, label: f.name }))} /></Field></div>
            ) : (
              <>
                <Field label="Avion"><Select value={form.aircraft} onChange={(v) => setForm({ ...form, aircraft: v, mach: "" })} options={(meta?.aircraft || []).map((a) => ({ value: a.code, label: `${a.code} — ${a.name}` }))} /></Field>
                <Field label="Départ"><Select value={form.origin} onChange={(v) => setForm({ ...form, origin: v })} options={apOptions} /></Field>
                <Field label="Arrivée"><Select value={form.dest} onChange={(v) => setForm({ ...form, dest: v })} options={apOptions} /></Field>
              </>
            )}
            {mode === "saved" && (
              <div className="lg:col-span-1"><Field label="Itinéraire"><div className="input flex items-center gap-2 bg-white"><Plane size={14} className="text-sky-600" />{form.origin} → {form.dest} · {form.aircraft}</div></Field></div>
            )}
            <Field label="Niveau de vol"><Select value={form.fl} onChange={(v) => setForm({ ...form, fl: Number(v) })} options={(meta?.flight_levels || [350]).map((f) => ({ value: f, label: `FL${f}` }))} /></Field>
            <Field label="Mach"><Select value={form.mach} onChange={(v) => setForm({ ...form, mach: v })} options={[{ value: "", label: "Croisière" }, ...machs.map((m) => ({ value: m, label: m }))]} /></Field>
            {mode === "saved" && <div className="hidden lg:block" />}
          </div>
          <div className="mt-5">
            <span className="label">Scénarios à comparer</span>
            <div className="flex flex-wrap gap-2">
              {(meta?.scenarios || []).map((s) => {
                const on = scen.includes(s);
                return (
                  <button key={s} onClick={() => setScen(on ? scen.filter((x) => x !== s) : [...scen, s])}
                    className={`rounded-md px-3 py-1.5 text-xs font-medium ring-1 ring-inset transition-colors ${on ? "bg-brand-50 text-brand-900 ring-brand-500" : "bg-white text-zinc-600 ring-zinc-200 hover:text-zinc-900 hover:ring-zinc-300"}`}>{s}</button>
                );
              })}
              <button onClick={() => setCustom({ ...custom, on: !custom.on })}
                className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium ring-1 ring-inset transition-colors ${custom.on ? "bg-brand-50 text-brand-900 ring-brand-500" : "bg-white text-zinc-600 ring-zinc-200 hover:text-zinc-900 hover:ring-zinc-300"}`}><Sparkles size={13} />Personnalisé</button>
            </div>
            {custom.on && (
              <div className="mt-4 grid gap-4 rounded-2xl bg-sky-50/60 p-4 md:grid-cols-5">
                {OBJ.map((o) => <Range key={o.key} label={o.label} value={custom[o.key]} onChange={(v) => setCustom({ ...custom, [o.key]: v })} format={(v) => v.toFixed(2)} />)}
              </div>
            )}
          </div>
        </Card>

        <ErrorBox error={state.error} />
        {state.loading && <Card><Loading label="Extraction du graphe et calcul des routes" /></Card>}
        {!state.loading && !res && (
          <Card>
            <CardHeader title="Carte des contraintes"
              subtitle="Espaces réglementés, zones météo et vent du scénario. Choisissez un vol puis lancez l'optimisation pour tracer les routes."
 />
            <div className="px-3 pb-3"><MapView layers={layers.data} height={580} /></div>
          </Card>
        )}
        {res && !res.feasible && !state.loading && (
          <Card>
            <CardHeader icon={Ban} title="Aucune route conforme" subtitle={res.reason} />
            <Table rows={res.blocked} columns={[{ key: "rule", label: "Règle bloquante" }, { key: "waypoints", label: "Waypoints interdits", align: "right", render: n0 }]} />
          </Card>
        )}
        {res?.feasible && !state.loading && (
          <>
            <div className="grid gap-6 lg:grid-cols-4">
              <Card className="p-3 lg:col-span-3"><MapView layers={layers.data} routes={mapRoutes} markers={markers} height={600} /></Card>
              <div className="space-y-4">
                <Stat icon={Fuel} label="Carburant vs distance minimale" value={res.gains ? `${signed(res.gains.fuel_kg / 1000, n1)} t` : "—"} delta={res.gains_pct ? `${signed(res.gains_pct.fuel_kg, n1)} %` : null} good={res.gains?.fuel_kg <= 0} />
                <Stat icon={Leaf} label="CO₂" value={res.gains ? `${signed(res.gains.co2_kg / 1000, n1)} t` : "—"} tone="green" />
                <Stat icon={Timer} label="Temps bloc" value={res.gains ? `${signed(res.gains.block_min)} min` : "—"} tone="navy" />
                <Stat icon={Euro} label="Coût" value={res.gains ? `${signed(res.gains.cost_eur)} €` : "—"} delta={res.gains_pct ? `${signed(res.gains_pct.cost_eur, n1)} %` : null} good={res.gains?.cost_eur <= 0} tone="flame" />
                <p className="px-1 text-xs text-navy-700/60">Meilleur scénario (coût) : <b>{res.best}</b> — FL{res.fl}, Mach {n2(res.mach)}, saison {res.season}.</p>
              </div>
            </div>

            <Card>
              <CardHeader icon={Gauge} title="Indicateurs de performance par scénario" subtitle="L'orthodromie sert de référence théorique : elle ignore les contraintes du graphe."
                right={<button className="btn-navy" onClick={save} disabled={!sel}><Save size={15} />Enregistrer « {sel} » dans Neo4j</button>} />
              {state.saved && (
                <div className="mx-5 mt-4 flex items-center gap-2 rounded-xl bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
                  <CheckCircle2 size={16} />Enregistré dans l'itinéraire <b>{state.saved.route_id}</b> (Leg, PASSES_THROUGH, CROSSES, SUBJECT_TO) — {state.saved.compliant ? "conforme" : "non conforme"}.
                </div>
              )}
              <Table rows={[["Orthodromie (référence théorique)", res.great_circle], ...scenarios].map(([n, r]) => ({ n, ...r.totals, v: r.n_violations }))}
                columns={[
                  { key: "n", label: "Scénario", render: (v) => (<button className={`text-left font-medium ${v === sel ? "text-sky-700" : ""}`} onClick={() => res.scenarios[v] && setSel(v)}>{v}</button>) },
                  { key: "dist_km", label: "Distance (km)", align: "right", render: n0 },
                  { key: "block_min", label: "Temps bloc", align: "right", render: hm },
                  { key: "fuel_kg", label: "Carburant (kg)", align: "right", render: n0 },
                  { key: "co2_kg", label: "CO₂ (kg)", align: "right", render: n0 },
                  { key: "cost_eur", label: "Coût (€)", align: "right", render: n0 },
                  { key: "turbulence_min", label: "Inconfort", align: "right", render: n0 },
                  { key: "avg_wind_kt", label: "Vent moyen (kt)", align: "right", render: n0 },
                  { key: "v", label: "Conformité", render: (v) => (v ? <StatusBadge status="non_conforme" /> : <StatusBadge status="conforme" />) },
                ]} />
            </Card>

            {cur && (
              <Card>
                <div className="flex flex-wrap items-center justify-between gap-3 px-5 pt-4">
                  <div className="flex items-center gap-2"><span className="label mb-0">Détail du scénario</span>
                    <Select className="w-64" value={sel} onChange={setSel} options={scenarios.map(([n]) => ({ value: n, label: n }))} /></div>
                  <Badge>FL{cur.totals.fl} · Mach {n2(cur.totals.mach)} · réserve {n0(cur.totals.reserve_kg)} kg · masse au décollage {n1(cur.totals.tow_kg / 1000)} t</Badge>
                </div>
                <Tabs value={tab} onChange={setTab} tabs={[
                  { value: "alerts", label: `Alertes (${cur.alerts.length})`, icon: AlertTriangle },
                  { value: "check", label: "Conformité (Constraint)", icon: ListChecks },
                  { value: "profile", label: "Profil de vent", icon: Wind },
                ]} />
                {tab === "alerts" && (
                  <Table rows={cur.alerts} empty="Aucune alerte sur cette route." columns={[
                    { key: "niveau", label: "Niveau", render: (v) => <SeverityBadge level={v} /> },
                    { key: "type", label: "Type" }, { key: "element", label: "Élément" },
                    { key: "message", label: "Message", wrap: true },
                  ]} />
                )}
                {tab === "check" && (
                  <Table rows={cur.check} columns={[
                    { key: "contrainte", label: "Contrainte", render: (v) => <span className="font-medium">{v}</span> },
                    { key: "type", label: "Type" },
                    { key: "statut", label: "Statut", render: (v) => <StatusBadge status={v} /> },
                    { key: "detail", label: "Détail", wrap: true },
                  ]} />
                )}
                {tab === "profile" && (
                  <div className="h-80 p-4">
                    <ResponsiveContainer>
                      <AreaChart data={cur.profile}>
                        <defs>
                          <linearGradient id="gGs" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#1662f5" stopOpacity={0.35} /><stop offset="1" stopColor="#1662f5" stopOpacity={0} /></linearGradient>
                          <linearGradient id="gW" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#ff6a3d" stopOpacity={0.3} /><stop offset="1" stopColor="#ff6a3d" stopOpacity={0} /></linearGradient>
                        </defs>
                        <CartesianGrid stroke="#f4f4f5" vertical={false} />
                        <XAxis dataKey="t_cum" tickFormatter={(v) => `${Math.round(v)}`} fontSize={12} tickLine={false} axisLine={false} />
                        <YAxis fontSize={12} tickLine={false} axisLine={false} />
                        <Tooltip content={<ChartTooltip labelFormatter={(v) => `${Math.round(v)} min de vol`} valueFormatter={(v) => `${n0(v)} kt`} />} />
                        <Legend verticalAlign="top" height={28} iconType="circle" wrapperStyle={{ fontSize: 12 }} />
                        <Area type="monotone" dataKey="gs_kt" name="Vitesse sol (kt)" stroke="#1662f5" fill="url(#gGs)" strokeWidth={2.5} />
                        <Area type="monotone" dataKey="wind_along_kt" name="Vent arrière (+) / de face (−)" stroke="#ff6a3d" fill="url(#gW)" strokeWidth={2} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </Card>
            )}

            <div className="grid gap-6 lg:grid-cols-2">
              <Card className="flex flex-col">
                <CardHeader icon={Target} title="Front de Pareto CO₂ / inconfort" subtitle="Sommes pondérées : choix du chemin à FL et Mach fixés" />
                {new Set((res.pareto || []).filter((p) => p.non_domine).map((p) => `${Math.round(p.x)}|${Math.round(p.y)}`)).size <= 1 ? (
                  <div className="flex flex-1 flex-col items-center justify-center gap-1.5 px-8 pb-8 pt-2 text-center">
                    <p className="text-sm font-medium text-zinc-900">Pas d'arbitrage sur ce vol</p>
                    <p className="max-w-sm text-sm text-zinc-500">
                      Le front de Pareto se réduit à un point : la route la moins émettrice est aussi la plus confortable
                      {res.pareto?.[0] ? ` (${n0(res.pareto[0].x / 1000)} t de CO₂, inconfort ${n0(res.pareto[0].y)}).` : "."}
                    </p>
                  </div>
                ) : (
                <div className="h-80 p-4">
                  <ResponsiveContainer>
                    <ScatterChart margin={{ left: 10, bottom: 10 }}>
                      <CartesianGrid stroke="#f4f4f5" />
                      <XAxis dataKey="x" name="CO₂ (kg)" type="number" domain={["auto", "auto"]} fontSize={12} tickFormatter={n0} />
                      <YAxis dataKey="y" name="Inconfort" type="number" fontSize={12} />
                      <ZAxis range={[90, 90]} />
                      <Tooltip content={<ChartTooltip valueFormatter={(v) => n0(v)} />} />
                      <Scatter name="Dominé" data={(res.pareto || []).filter((p) => !p.non_domine)} fill="#bcd6ff" />
                      <Scatter name="Non dominé" data={(res.pareto || []).filter((p) => p.non_domine)} fill="#ff6a3d" line={{ stroke: "#ff6a3d" }} />
                      <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
                    </ScatterChart>
                  </ResponsiveContainer>
                </div>
                )}
              </Card>
              <Card className="flex flex-col">
                <CardHeader icon={Gauge} title="Arbitrage durée / carburant" subtitle="Énumération niveau de vol × Mach"
                  right={sweep && <button className="btn-ghost" onClick={runSweep} disabled={sweep?.loading}><Play size={14} />Recalculer</button>} />
                {!sweep && (
                  <div className="flex flex-1 flex-col items-center justify-center gap-3 px-6 pb-8 pt-2 text-center">
                    <p className="max-w-xs text-sm text-zinc-500">Une route optimale par couple niveau de vol × Mach, pour comparer durée et carburant (environ 5 s).</p>
                    <button className="btn-primary" onClick={runSweep}><Play size={14} />Lancer le balayage</button>
                  </div>
                )}
                {sweep?.loading && <Loading />}
                <ErrorBox error={sweep?.error} />
                {sweep?.points && (
                  <div className="h-80 p-4">
                    <ResponsiveContainer>
                      <ScatterChart margin={{ left: 10, bottom: 10 }}>
                        <CartesianGrid stroke="#f4f4f5" />
                        <XAxis dataKey="block_min" name="Temps bloc (min)" type="number" domain={["auto", "auto"]} fontSize={12} />
                        <YAxis dataKey="fuel_kg" name="Carburant (kg)" type="number" domain={["auto", "auto"]} fontSize={12} tickFormatter={n0} />
                        <ZAxis range={[80, 80]} />
                        <Tooltip content={<ChartTooltip valueFormatter={(v) => n0(v)} />} />
                        <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
                        {[330, 350, 370, 390].map((fl) => (
                          <Scatter key={fl} name={`FL${fl}`} data={sweep.points.filter((p) => p.fl === fl)} fill={FL_COLORS[fl]} />
                        ))}
                      </ScatterChart>
                    </ResponsiveContainer>
                    {sweep.best && <p className="text-xs text-navy-700/60">Coût minimal : FL{sweep.best.fl}, Mach {n2(sweep.best.mach)} — {n0(sweep.best.cost_eur)} €</p>}
                  </div>
                )}
              </Card>
            </div>
          </>
        )}
      </PageBody>
    </>
  );
}
