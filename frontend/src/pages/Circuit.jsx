import { useEffect, useState } from "react";
import { Compass, Play, Save, Fuel, Leaf, Euro, Wind, CalendarDays, MapPin, PlaneTakeoff, PlaneLanding, BedDouble, CheckCircle2, ListOrdered } from "lucide-react";
import { api } from "../lib/api";
import { useToast } from "../lib/toast";
import { useMeta } from "../lib/meta";
import { useSettings } from "../lib/settings";
import { n0, n1, signed, hm, ROUTE_COLORS } from "../lib/format";
import PageHero, { PageBody } from "../components/PageHero";
import { Card, CardHeader, Stat, Table, Loading, ErrorBox, Field, Select, Range, Toggle, Badge } from "../components/ui";
import MapView from "../components/MapView";

export default function Circuit() {
  const { meta } = useMeta();
  const { settings } = useSettings();
  const circs = (meta?.itineraries || []).filter((r) => r.type === "CIRCUIT");
  const [rid, setRid] = useState("CIRCUIT_MED");
  const [w, setW] = useState({ w_comfort: 1, w_duration: 0, hourly_cost: 600 });
  const [showCat, setShowCat] = useState(false);
  const [data, setData] = useState(null);
  const [st, setSt] = useState({ loading: false, error: null, saved: false });
  const toast = useToast();

  const run = async (save = false) => {
    setSt({ loading: !save, error: null, saved: false });
    try {
      const d = await api.circuit({ settings, route_id: rid, ...w, save });
      setData(d); setSt({ loading: false, error: null, saved: save });
      if (save) toast("Circuit enregistré", { text: d.optimized?.kpi?.ordre });
    } catch (e) { setSt({ loading: false, error: e, saved: false }); toast("Échec de l'ordonnancement", { type: "error", text: e.message }); }
  };
  useEffect(() => { run(); }, [settings, rid]); // eslint-disable-line react-hooks/exhaustive-deps

  const ko = data?.optimized?.kpi, kc = data?.catalogue?.kpi;
  const stops = Object.fromEntries((data?.stops || []).map((s) => [s.icao, s]));
  const legs = data?.optimized?.legs || [];
  const routes = [
    ...(showCat && data?.catalogue ? data.catalogue.legs.map((l) => ({ coords: l.coords, color: "#94a3b8", dashed: true, label: `Catalogue ${l.seq}. ${l.origine} → ${l.destination}` })) : []),
    ...legs.map((l, i) => ({ coords: l.coords, color: ROUTE_COLORS[i % ROUTE_COLORS.length], label: `${l.seq}. ${l.origine} → ${l.destination} — ${l.depart_local} / ${l.arrivee_local}` })),
  ];
  const markers = legs.map((l, i) => ({ lat: l.coords[0][0], lon: l.coords[0][1], number: i === 0 ? "B" : i, color: i === 0 ? "#0d1849" : ROUTE_COLORS[i % ROUTE_COLORS.length], label: `${stops[l.origine]?.city || l.origine} (${l.origine})` }));

  return (
    <>
      <PageHero icon={Compass} eyebrow="Modèle 3 — OR-Tools CP-SAT" title="Ordonnancement des escales d'un circuit"
        subtitle="Ordre des escales et horaires d'une croisière aérienne : séjours minimum et maximum, fenêtre d'arrivée, départs entre 08:00 et 20:00 locales, couvre-feux et durée maximale, avec des coûts asymétriques liés au vent." />
      <PageBody>
        <Card className="p-5">
          <div className="grid items-end gap-4 md:grid-cols-2 lg:grid-cols-6">
            <div className="lg:col-span-2"><Field label="Circuit (Route)"><Select value={rid} onChange={setRid} options={circs.map((c) => ({ value: c.id, label: c.name }))} /></Field></div>
            <Range label="Poids du confort" value={w.w_comfort} onChange={(v) => setW({ ...w, w_comfort: v })} min={0} max={5} step={0.5} format={(v) => v.toFixed(1)} />
            <Range label="Poids de la durée" value={w.w_duration} onChange={(v) => setW({ ...w, w_duration: v })} min={0} max={2} step={0.25} format={(v) => v.toFixed(2)} />
            <Field label="Coût horaire du circuit (€/h)"><input type="number" className="input" value={w.hourly_cost} onChange={(e) => setW({ ...w, hourly_cost: Number(e.target.value) })} /></Field>
            <button className="btn-flame btn-shine" onClick={() => run(false)} disabled={st.loading}><Play size={16} />Ordonnancer</button>
          </div>
        </Card>
        <ErrorBox error={st.error} />
        {st.loading && <Card><Loading label="Calcul de la matrice des routes et résolution CP-SAT" /></Card>}
        {data && !data.feasible && <ErrorBox error={{ message: data.status }} />}
        {data?.feasible && !st.loading && (
          <>
            <Card className="p-5">
              <div className="flex flex-wrap items-center gap-3">
                <ListOrdered size={18} className="text-sky-600" />
                <span className="text-sm font-semibold text-navy-900">Ordre optimisé</span>
                <div className="flex flex-wrap items-center gap-1.5">
                  {ko.ordre.split(" → ").map((a, i, arr) => (
                    <span key={i} className="flex items-center gap-1.5">
                      <Badge className={i === 0 || i === arr.length - 1 ? "bg-navy-800 text-white ring-navy-800" : "bg-sky-50 text-sky-700 ring-sky-200"}>{stops[a]?.city || a}</Badge>
                      {i < arr.length - 1 && <span className="text-sky-400">—</span>}
                    </span>
                  ))}
                </div>
              </div>
              {kc && <p className="mt-2 pl-8 text-xs text-navy-700/60">Ordre du catalogue : {kc.ordre}</p>}
            </Card>
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
              <Stat icon={Fuel} label="Carburant" value={`${n1(ko.carburant_kg / 1000)} t`} delta={kc ? `${signed((ko.carburant_kg - kc.carburant_kg) / 1000, n1)} t` : null} good={kc ? ko.carburant_kg <= kc.carburant_kg : undefined} sub="vs catalogue" tone="flame" />
              <Stat icon={Leaf} label="CO₂" value={`${n0(ko.co2_kg / 1000)} t`} delta={kc ? `${signed((ko.co2_kg - kc.co2_kg) / 1000)} t` : null} good={kc ? ko.co2_kg <= kc.co2_kg : undefined} tone="green" />
              <Stat icon={Euro} label="Coût des vols" value={`${n0(ko.cout_vols_eur)} €`} delta={kc ? `${signed(ko.cout_vols_eur - kc.cout_vols_eur)} €` : null} good={kc ? ko.cout_vols_eur <= kc.cout_vols_eur : undefined} />
              <Stat icon={Wind} label="Inconfort" value={n0(ko.inconfort)} delta={kc ? signed(ko.inconfort - kc.inconfort) : null} good={kc ? ko.inconfort <= kc.inconfort : undefined} />
              <Stat icon={CalendarDays} label="Durée totale" value={`${n1(ko.duree_totale_h / 24)} j`} sub={`${n1(ko.temps_vol_h)} h de vol`} tone="navy" />
            </div>
            <div className="grid gap-6 lg:grid-cols-5">
              <Card className="lg:col-span-3">
                <CardHeader icon={MapPin} title="Carte du circuit" subtitle="Routes optimales entre escales (modèle 1), numérotées dans l'ordre de visite"
                  right={<div className="w-52"><Toggle checked={showCat} onChange={setShowCat} label="Ordre du catalogue" /></div>} />
                <div className="p-3"><MapView height={500} routes={routes} markers={markers} /></div>
              </Card>
              <Card className="lg:col-span-2">
                <CardHeader icon={CalendarDays} title="Itinéraire planifié" subtitle={`Départs ${data.dep_window.join(" – ")} locales`}
                  right={<button className="btn-navy px-4" onClick={() => run(true)}><Save size={15} />Neo4j</button>} />
                {st.saved && <div className="mx-5 mt-3 flex items-center gap-2 rounded-xl bg-emerald-50 px-4 py-2 text-sm text-emerald-800"><CheckCircle2 size={16} />Circuit enregistré (Leg, trajectoires, zones traversées).</div>}
                <ol className="relative max-h-[470px] space-y-0 overflow-y-auto px-5 py-4">
                  {legs.map((l, i) => (
                    <li key={l.seq} className="relative border-l-2 border-sky-100 pb-5 pl-6 last:pb-0">
                      <span className="absolute -left-[13px] top-0 grid h-6 w-6 place-items-center rounded-full text-[0.6875rem] font-bold text-white" style={{ background: ROUTE_COLORS[i % ROUTE_COLORS.length] }}>{l.seq}</span>
                      <p className="text-sm font-semibold text-navy-900">{stops[l.origine]?.city || l.origine} → {stops[l.destination]?.city || l.destination}</p>
                      <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-navy-700/70">
                        <span className="flex items-center gap-1"><PlaneTakeoff size={13} />{l.depart_local}</span>
                        <span className="flex items-center gap-1"><PlaneLanding size={13} />{l.arrivee_local}</span>
                        <span>{hm(l.bloc_min)} · {n0(l.carburant_kg)} kg</span>
                      </div>
                      {l.sejour_h > 0 && <p className="mt-1 flex items-center gap-1 text-xs text-sky-700"><BedDouble size={13} />Séjour {n1(l.sejour_h)} h</p>}
                      {l.zones_meteo && <p className="mt-1 text-[0.6875rem] text-flame-600">Zones météo : {l.zones_meteo}</p>}
                    </li>
                  ))}
                </ol>
              </Card>
            </div>
            <Card>
              <CardHeader icon={MapPin} title="Escales et contraintes (CALLS_AT)" subtitle="Lues dans Neo4j : durées de séjour, fenêtres d'arrivée, ordre du catalogue" />
              <Table rows={data.stops} columns={[
                { key: "icao", label: "OACI", render: (v) => <span className="font-semibold">{v}</span> },
                { key: "city", label: "Ville" }, { key: "role", label: "Rôle", render: (v) => <Badge>{v}</Badge> },
                { key: "stay_min_h", label: "Séjour min (h)", align: "right", render: n0 },
                { key: "stay_max_h", label: "Séjour max (h)", align: "right", render: n0 },
                { key: "window_start_h", label: "Fenêtre (h)", render: (v, r) => (v >= 0 ? `${n0(v)} – ${n0(r.window_end_h)}` : "—") },
                { key: "catalogue_seq", label: "Ordre catalogue", align: "right" },
                { key: "note", label: "Note", wrap: true },
              ]} />
            </Card>
          </>
        )}
      </PageBody>
    </>
  );
}
