import { useNavigate, useParams } from "react-router-dom";
import { useMemo, useState } from "react";
import { Plane, Weight, Gauge, Ruler, Users, Fuel, ArrowUpToLine, ShieldCheck, Timer, MapPin, ListChecks, Scale, Search } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/useAsync";
import { n0, n2, tonnes } from "../lib/format";
import PageHero, { PageBody } from "../components/PageHero";
import { Card, CardHeader, Stat, Table, Loading, ErrorBox, Badge, Tabs } from "../components/ui";
import MapView from "../components/MapView";

export default function Aircraft() {
  const { code } = useParams();
  const nav = useNavigate();
  const list = useAsync(() => api.aircraft(), []);
  const current = code || "A359";
  const detail = useAsync(() => api.aircraftDetail(current), [current]);
  const [tab, setTab] = useState("constraints");
  const [q, setQ] = useState("");
  const d = detail.data;
  const a = d?.card;
  const airports = useMemo(
    () => (d?.compatible_airports || []).filter((p) => `${p.icao} ${p.iata} ${p.name} ${p.city} ${p.country}`.toLowerCase().includes(q.toLowerCase())),
    [d, q],
  );

  return (
    <>
      <PageHero icon={Plane} eyebrow="Fiche avion" title={a ? a.name : "Fiche avion"}
        subtitle="Caractéristiques techniques (OpenAP), réglementations auxquelles l'avion est soumis, contraintes explicites et aéroports compatibles, lues dans Neo4j.">
        <div className="inline-flex shrink-0 rounded-lg bg-zinc-100 p-0.5">
          {(list.data || []).map((x) => (
            <button key={x.code} onClick={() => nav(`/aircraft/${x.code}`)}
              className={`rounded-md px-3.5 py-1.5 text-left transition-colors ${x.code === current ? "bg-white shadow-sm" : "hover:bg-zinc-50/60"}`}>
              <p className={`text-sm font-medium ${x.code === current ? "text-zinc-900" : "text-zinc-600"}`}>{x.code}</p>
              <p className="text-[0.6875rem] text-zinc-500">{x.engines} moteurs · {n0(x.pax_max)} places</p>
            </button>
          ))}
        </div>
      </PageHero>
      <PageBody>
        <ErrorBox error={detail.error} />
        {detail.loading && !a ? <Card><Loading label="Chargement" /></Card> : a && (
          <>
            <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
              <Stat icon={Weight} label="Masse max. au décollage" value={tonnes(a.mtow_kg)} />
              <Stat icon={Gauge} label="Mach de croisière" value={n2(a.mach_cruise)} sub={`MMO ${n2(a.mmo)}`} />
              <Stat icon={Ruler} label="Rayon d'action" value={`${n0(a.range_km)} km`} />
              <Stat icon={Users} label="Passagers" value={n0(a.pax_max)} sub={`typique ${n0(a.pax_typical)}`} />
              <Stat icon={Fuel} label="Carburant max." value={tonnes(a.max_fuel_kg)} tone="flame" />
              <Stat icon={ArrowUpToLine} label="Plafond" value={`${n0(a.ceiling_ft)} ft`} tone="navy" />
            </div>
            <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
              <Stat icon={MapPin} label="Piste requise" value={`${n0(a.runway_req_m)} m`} />
              <Stat icon={Timer} label="ETOPS" value={a.engines === 2 ? `${n0(a.etops_min)} min` : "Non concerné"} sub={`${n0(a.oei_speed_kt)} kt sur un moteur`} />
              <Stat icon={ShieldCheck} label="NAT HLA / RVSM" value={`${a.nat_hla ? "Oui" : "Non"} / ${a.rvsm ? "Oui" : "Non"}`} tone={a.nat_hla ? "green" : "red"} />
              <Stat icon={Gauge} label="Mach envisagés" value={a.mach_options.replaceAll(";", " · ")} sub={a.engine_model} />
            </div>
            <div className="grid gap-6 lg:grid-cols-5">
              <Card className="lg:col-span-3">
                <CardHeader icon={MapPin} title={`Aéroports compatibles : ${n0(d.compatible_airports.length)}`}
                  subtitle="Relation (Aircraft)-[:COMPATIBLE_WITH]->(Airport) : piste la plus longue ≥ piste requise" />
                <div className="p-3">
                  <MapView height={430} center={[40, -5]} zoom={3}
                    points={airports.map((p) => ({ lat: p.lat, lon: p.lon, label: `${p.icao} ${p.name} — ${n0(p.runway_m)} m` }))} />
                </div>
              </Card>
              <Card className="lg:col-span-2">
                <CardHeader icon={Search} title="Rechercher un aéroport" subtitle="Marge de piste par rapport à l'exigence de l'avion" />
                <div className="p-4"><input className="input" placeholder="Code OACI, ville, pays…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
                <Table maxHeight={360} rows={airports.slice(0, 300)} columns={[
                  { key: "icao", label: "OACI", render: (v) => <span className="font-semibold">{v}</span> },
                  { key: "city", label: "Ville" },
                  { key: "country", label: "Pays" },
                  { key: "runway_m", label: "Piste (m)", align: "right", render: n0 },
                  { key: "marge_piste_m", label: "Marge (m)", align: "right", render: n0 },
                ]} />
              </Card>
            </div>
            <Card>
              <Tabs value={tab} onChange={setTab} tabs={[
                { value: "constraints", label: `Contraintes (${d.constraints.length})`, icon: ListChecks },
                { value: "regulations", label: `Réglementations (${d.regulations.length})`, icon: Scale },
              ]} />
              {tab === "constraints" ? (
                <Table rows={d.constraints} columns={[
                  { key: "contrainte", label: "Contrainte", render: (v) => <span className="font-medium">{v}</span> },
                  { key: "type", label: "Type", render: (v) => <Badge>{v}</Badge> },
                  { key: "sujet", label: "Sujet" },
                  { key: "attribut", label: "Attribut" },
                  { key: "operateur", label: "Opérateur" },
                  { key: "valeur", label: "Valeur", wrap: true },
                  { key: "dure", label: "Nature", render: (v) => <Badge className={v ? "bg-red-50 text-red-700 ring-red-200" : "bg-indigo-50 text-indigo-700 ring-indigo-200"}>{v ? "Dure" : "Souple"}</Badge> },
                  { key: "regle", label: "Règle" },
                ]} />
              ) : (
                <Table rows={d.regulations} columns={[
                  { key: "name", label: "Réglementation", render: (v) => <span className="font-medium">{v}</span> },
                  { key: "category", label: "Catégorie", render: (v) => <Badge>{v}</Badge> },
                  { key: "authority", label: "Autorité" },
                  { key: "hard", label: "Nature", render: (v) => (v ? "Dure" : "Souple") },
                  { key: "description", label: "Description", wrap: true },
                ]} />
              )}
            </Card>
          </>
        )}
      </PageBody>
    </>
  );
}
