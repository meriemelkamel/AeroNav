import { useEffect, useState } from "react";
import { Clock3, Play, Save, Euro, Fuel, Timer, CheckCircle2, PlaneLanding, BadgeEuro, TrendingUp, CalendarClock, Map as MapIcon } from "lucide-react";
import { ResponsiveContainer, AreaChart, Area, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from "recharts";
import { useToast } from "../lib/toast";
import { api } from "../lib/api";
import { useMeta } from "../lib/meta";
import { useSettings } from "../lib/settings";
import { n0, n2, signed, ROUTE_COLORS } from "../lib/format";
import PageHero, { PageBody } from "../components/PageHero";
import { Card, CardHeader, Stat, Table, Loading, ErrorBox, Field, Select, Range, Toggle, Badge, ChartTooltip } from "../components/ui";
import MapView from "../components/MapView";

const toMin = (s) => { const [h, m] = String(s).split(":").map(Number); return h * 60 + m; };
const hhmm = (m) => `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(Math.round(m % 60)).padStart(2, "0")}`;

function Gantt({ data, curfews }) {
  const opt = data.optimized.plan, ref = data.reference.plan;
  const all = opt.flatMap((p, i) => [toMin(p.dep_prog), toMin(p.arr_prog), p.dep_min, p.arr_min, ref[i].dep_min, ref[i].arr_min]);
  const t0 = Math.floor((Math.min(...all) - 30) / 60) * 60, t1 = Math.ceil((Math.max(...all, toMin("23:45")) + 30) / 60) * 60;
  const x = (t) => `${(100 * (t - t0)) / (t1 - t0)}%`;
  const w = (a, b) => `${(100 * (b - a)) / (t1 - t0)}%`;
  const hours = []; for (let h = t0; h <= t1; h += 60) hours.push(h);
  const labels = hours.filter((h) => ((h - t0) / 60) % 2 === 0);
  const dests = new Set(opt.map((p) => p.destination));
  return (
    <div className="p-5">
      <div className="relative ml-40 h-6 text-[0.625rem] text-navy-700/50">
        {labels.map((h) => <span key={h} className="absolute -translate-x-1/2" style={{ left: x(h) }}>{hhmm(h)}</span>)}
      </div>
      <div className="relative">
        {Object.entries(curfews).filter(([k]) => dests.has(k)).map(([k, [lo]]) => (
          <div key={k} className="absolute bottom-0 top-0 z-10 border-l-2 border-dashed border-red-500"
            style={{ left: `calc(10rem + (100% - 10rem) * ${(toMin(lo) - t0) / (t1 - t0)})` }} title={`Couvre-feu ${k} ${lo}`} />
        ))}
        {opt.map((p, i) => (
          <div key={p.id} className="flex items-center border-t border-sky-50 py-2">
            <div className="w-40 shrink-0 pr-3 text-xs"><p className="font-semibold text-navy-900">{p.vol}</p><p className="text-navy-700/60">{p.origine} → {p.destination}</p></div>
            <div className="relative h-12 flex-1 rounded-lg bg-sky-50/50">
              {hours.map((h) => <div key={h} className="absolute bottom-0 top-0 border-l border-white" style={{ left: x(h) }} />)}
              <div className="absolute top-1 h-3 rounded-full bg-slate-300" style={{ left: x(toMin(p.dep_prog)), width: w(toMin(p.dep_prog), toMin(p.arr_prog)) }} title={`Programmé ${p.dep_prog}–${p.arr_prog}`} />
              <div className="absolute top-[18px] h-3 rounded-sm bg-sky-600" style={{ left: x(p.dep_min), width: w(p.dep_min, p.arr_min) }} title={`Optimisé ${p.dep}–${p.arr} (M${p.mach})`} />
              <div className={`absolute top-[34px] h-3 rounded-full ${ref[i].deroutement ? "bg-red-500" : "bg-flame-500"}`} style={{ left: x(ref[i].dep_min), width: w(ref[i].dep_min, ref[i].arr_min) }} title={`Référence ${ref[i].dep}–${ref[i].arr}`} />
            </div>
          </div>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap gap-4 pl-40 text-xs text-navy-700/70">
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-6 rounded-full bg-slate-300" />Programmé</span>
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-6 rounded-sm bg-sky-600" />Optimisé (OR-Tools)</span>
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-6 rounded-full bg-flame-500" />Mach fixe {data.reference.mach}</span>
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-6 rounded-full bg-red-500" />Déroutement</span>
        <span className="flex items-center gap-1.5"><span className="h-3 border-l-2 border-dashed border-red-500" />Couvre-feu</span>
      </div>
    </div>
  );
}

export default function Rotation() {
  const { meta } = useMeta();
  const { settings } = useSettings();
  const rots = (meta?.itineraries || []).filter((r) => r.type === "ROTATION");
  const [rid, setRid] = useState("ROT_ORY_A320");
  const [legs, setLegs] = useState([]);
  const [p, setP] = useState({ leg: "ROT_ORY_A320_L5", delay: 25, slotOn: false, slotLeg: "ROT_ORY_A320_L3", slot: "12:10", sens: false });
  const [data, setData] = useState(null);
  const [st, setSt] = useState({ loading: false, error: null, saved: false });
  const toast = useToast();

  useEffect(() => { api.itinerary(rid).then((d) => setLegs(d.legs)).catch(() => {}); }, [rid]);
  const run = async (save = false) => {
    setSt({ loading: !save, error: null, saved: false });
    try {
      const d = await api.rotation({
        settings, route_id: rid, delays: { [p.leg]: p.delay }, slots: p.slotOn ? { [p.slotLeg]: p.slot } : {},
        save, sensitivity_leg: p.sens ? p.leg : null,
      });
      setData(d); setSt({ loading: false, error: null, saved: save });
      if (save) toast("Plan enregistré", { text: `Nœuds Leg de ${rid} mis à jour` });
    } catch (e) { setSt({ loading: false, error: e, saved: false }); toast("Échec de la résolution", { type: "error", text: e.message }); }
  };
  useEffect(() => { run(); }, [settings]); // eslint-disable-line react-hooks/exhaustive-deps

  const legOpts = legs.map((l) => ({ value: l.leg, label: `${l.number} ${l.origin} → ${l.dest} (${l.sched_dep})` }));
  const ko = data?.optimized.kpi, kr = data?.reference.kpi;
  const cols = [
    { key: "vol", label: "Vol", render: (v) => <span className="font-semibold">{v}</span> },
    { key: "origine", label: "De" }, { key: "destination", label: "Vers" },
    { key: "mach", label: "Mach", align: "right", render: n2 },
    { key: "dep_prog", label: "Dép. prévu" }, { key: "dep", label: "Départ" },
    { key: "arr_prog", label: "Arr. prévue" }, { key: "arr", label: "Arrivée" },
    { key: "retard_arr_min", label: "Retard", align: "right", render: (v) => `${n0(Math.abs(v) < 0.5 ? 0 : v)} min` },
    { key: "reduction_escale_min", label: "Escale réduite", align: "right", render: (v) => `${n0(Math.abs(v) < 0.5 ? 0 : v)} min` },
    { key: "carburant_kg", label: "Carburant", align: "right", render: n0 },
    { key: "deroutement", label: "Statut", render: (v, r) => v ? <Badge className="bg-red-50 text-red-700 ring-red-200">Déroutement</Badge> : r.indemnisation_ce261 ? <Badge className="bg-amber-50 text-amber-700 ring-amber-200">CE 261</Badge> : <Badge className="bg-emerald-50 text-emerald-700 ring-emerald-200">OK</Badge> },
  ];

  return (
    <>
      <PageHero icon={Clock3} eyebrow="Modèle 2 — PLNE OR-Tools (SCIP)" title="Arbitrage vitesse, consommation et horaires"
        subtitle="Après un aléa, faut-il accélérer ? Le solveur choisit le Mach de chaque tronçon et les réductions d'escale, en tenant compte des couvre-feux lus dans Neo4j, du coût des retards et des indemnisations CE 261." />
      <PageBody>
        <Card className="p-5">
          <div className="grid items-end gap-4 md:grid-cols-2 lg:grid-cols-6">
            <Field label="Rotation"><Select value={rid} onChange={setRid} options={rots.map((r) => ({ value: r.id, label: r.name }))} /></Field>
            <div className="lg:col-span-2"><Field label="Tronçon perturbé"><Select value={p.leg} onChange={(v) => setP({ ...p, leg: v })} options={legOpts} /></Field></div>
            <div className="lg:col-span-2"><Range label="Retard au départ" value={p.delay} onChange={(v) => setP({ ...p, delay: v })} min={0} max={240} step={1} format={(v) => `${v} min`} /></div>
            <button className="btn-flame btn-shine" onClick={() => run(false)} disabled={st.loading}><Play size={16} />Résoudre</button>
          </div>
          <div className="mt-4 grid gap-4 md:grid-cols-4">
            <Toggle checked={p.slotOn} onChange={(v) => setP({ ...p, slotOn: v })} label="Créneau ATC imposé" />
            {p.slotOn && <Field label="Tronçon régulé"><Select value={p.slotLeg} onChange={(v) => setP({ ...p, slotLeg: v })} options={legOpts} /></Field>}
            {p.slotOn && <Field label="Heure du créneau"><input className="input" value={p.slot} onChange={(e) => setP({ ...p, slot: e.target.value })} /></Field>}
            <Toggle checked={p.sens} onChange={(v) => setP({ ...p, sens: v })} label="Analyse de sensibilité (≈10 s)" />
          </div>
        </Card>
        <ErrorBox error={st.error} />
        {st.loading && <Card><Loading label="Résolution de la PLNE" /></Card>}
        {data && !st.loading && (
          <>
            <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
              <Stat icon={Euro} label="Coût total" value={`${n0(ko.cout_total_eur)} €`} delta={`${signed(ko.cout_total_eur - kr.cout_total_eur)} €`} good={ko.cout_total_eur <= kr.cout_total_eur} sub="vs Mach fixe" />
              <Stat icon={Fuel} label="Carburant" value={`${n0(ko.carburant_kg)} kg`} delta={`${signed(ko.carburant_kg - kr.carburant_kg)} kg`} good={ko.carburant_kg <= kr.carburant_kg} tone="flame" />
              <Stat icon={Timer} label="Retard cumulé" value={`${n0(ko.retard_cumule_min)} min`} delta={`${signed(ko.retard_cumule_min - kr.retard_cumule_min)} min`} good={ko.retard_cumule_min <= kr.retard_cumule_min} />
              <Stat icon={CheckCircle2} label="Ponctualité (≤ 15 min)" value={`${n0(ko.ponctualite_pct)} %`} delta={`${signed(ko.ponctualite_pct - kr.ponctualite_pct)} pts`} good={ko.ponctualite_pct >= kr.ponctualite_pct} tone="green" />
              <Stat icon={PlaneLanding} label="Déroutements" value={n0(ko.deroutements)} delta={`${signed(ko.deroutements - kr.deroutements)}`} good={ko.deroutements <= kr.deroutements} tone="red" />
              <Stat icon={BadgeEuro} label="Vols indemnisés CE 261" value={n0(ko.vols_ce261)} delta={`${signed(ko.vols_ce261 - kr.vols_ce261)}`} good={ko.vols_ce261 <= kr.vols_ce261} tone="navy" />
            </div>
            <div className="grid gap-6 lg:grid-cols-5">
              <Card className="flex flex-col lg:col-span-2">
                <CardHeader icon={MapIcon} title="Carte des routes et escales" subtitle="Routes optimales du modèle 1 pour chaque tronçon" />
                <div className="relative min-h-[430px] flex-1"><div className="absolute inset-3 top-0">
                  <MapView height="100%" routes={data.legs.map((l, i) => ({ coords: l.coords, color: ROUTE_COLORS[i % ROUTE_COLORS.length], label: `${l.number} ${l.origin} → ${l.dest}` }))}
                    markers={data.legs.map((l, i) => ({ lat: l.coords[0][0], lon: l.coords[0][1], number: i + 1, color: ROUTE_COLORS[i % ROUTE_COLORS.length], label: `${i + 1}. ${l.origin}` }))} />
                </div></div>
              </Card>
              <Card className="lg:col-span-3">
                <CardHeader icon={CalendarClock} title="Programme de la journée" subtitle="Programmé, optimisé et politique à Mach fixe"
                  right={<button className="btn-navy" onClick={() => run(true)}><Save size={15} />Enregistrer dans Neo4j</button>} />
                {st.saved && <div className="mx-5 mt-3 flex items-center gap-2 rounded-xl bg-emerald-50 px-4 py-2 text-sm text-emerald-800"><CheckCircle2 size={16} />Plan enregistré dans les nœuds Leg de {rid}.</div>}
                <Gantt data={data} curfews={data.curfews} />
              </Card>
            </div>
            <Card><CardHeader icon={Clock3} title="Plan optimisé" subtitle="Choix du Mach, horaires, retards" /><Table rows={data.optimized.plan} columns={cols} /></Card>
            <Card><CardHeader icon={Clock3} title={`Référence : Mach constant ${data.reference.mach}`} /><Table rows={data.reference.plan} columns={cols} /></Card>
            {data.sensitivity && (
              <Card>
                <CardHeader icon={TrendingUp} title="Sensibilité du coût au retard" subtitle="Coût total de la rotation selon le retard du tronçon perturbé" />
                <div className="h-80 p-4">
                  <ResponsiveContainer>
                    <AreaChart data={data.sensitivity}>
                      <defs>
                        <linearGradient id="sO" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#1662f5" stopOpacity={0.3} /><stop offset="1" stopColor="#1662f5" stopOpacity={0} /></linearGradient>
                        <linearGradient id="sR" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#ff6a3d" stopOpacity={0.25} /><stop offset="1" stopColor="#ff6a3d" stopOpacity={0} /></linearGradient>
                      </defs>
                      <CartesianGrid stroke="#f4f4f5" vertical={false} />
                      <XAxis dataKey="retard" fontSize={12} tickLine={false} axisLine={false} />
                      <YAxis fontSize={12} tickFormatter={(v) => `${n0(v / 1000)} k€`} tickLine={false} axisLine={false} />
                      <Tooltip content={<ChartTooltip labelFormatter={(v) => `${v} min de retard`} valueFormatter={(v) => `${n0(v)} €`} />} />
                      <Legend verticalAlign="top" height={28} iconType="circle" wrapperStyle={{ fontSize: 12 }} />
                      <Area type="stepAfter" dataKey="mach_fixe" name={`Mach fixe ${data.reference.mach}`} stroke="#ff6a3d" fill="url(#sR)" strokeWidth={2.5} />
                      <Area type="stepAfter" dataKey="optimise" name="Optimisé (OR-Tools)" stroke="#1662f5" fill="url(#sO)" strokeWidth={2.5} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </Card>
            )}
          </>
        )}
      </PageBody>
    </>
  );
}
