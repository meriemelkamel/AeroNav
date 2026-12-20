import { Link } from "react-router-dom";
import {
  ArrowRight, Plane, Route as RouteIcon, Clock3, Compass, Network, ShieldCheck, Database, Workflow, Cpu,
  LayoutDashboard, MapPin, Scale, CloudSun, Waypoints, TrendingDown, Ban,
} from "lucide-react";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend } from "recharts";
import { useMeta } from "../lib/meta";
import { useSettings } from "../lib/settings";
import { useAsync } from "../lib/useAsync";
import { api } from "../lib/api";
import { n0, n1 } from "../lib/format";
import { Card, Stat, CountUp, ChartTooltip, CardHeader } from "../components/ui";
import PageHero from "../components/PageHero";

const MODULES = [
  { to: "/aircraft", icon: Plane, title: "Fiche avion", text: "Caractéristiques, règles, contraintes et aéroports compatibles." },
  { to: "/routes", icon: RouteIcon, title: "Routage météo-optimal", text: "Plus court chemin multi-objectif sous contraintes, scénarios comparables." },
  { to: "/rotation", icon: Clock3, title: "Vitesse et horaires", text: "Arbitrage vitesse, consommation et ponctualité sur une rotation." },
  { to: "/circuit", icon: Compass, title: "Ordonnancement des escales", text: "Ordre et horaires d'un circuit sous fenêtres de temps." },
  { to: "/graph", icon: Network, title: "Graphe de connaissances", text: "Schéma Neo4j, statistiques et requêtes Cypher." },
  { to: "/validation", icon: ShieldCheck, title: "Validation", text: "Cas réalistes et intérêt du couplage graphe + RO." },
];
const STEPS = [
  { icon: Database, title: "Neo4j", text: "Avions, aéroports, routes, météo, règles, contraintes" },
  { icon: Workflow, title: "Cypher", text: "Extraction des données et des contraintes" },
  { icon: Cpu, title: "Solveurs", text: "NetworkX, OR-Tools SCIP et CP-SAT" },
  { icon: Database, title: "Retour au graphe", text: "Leg, CROSSES, SUBJECT_TO, indicateurs" },
  { icon: LayoutDashboard, title: "Décision", text: "Cartes, indicateurs, alertes, scénarios" },
];
const STACK = ["Neo4j", "Cypher", "NetworkX", "OR-Tools", "FastAPI", "React"];

export default function Home() {
  const { health } = useMeta();
  const { settings } = useSettings();
  const val = useAsync(() => api.validation(settings.season), [settings.season]);
  const c = health?.counts || {};
  const routes = (val.data?.validation_routes || []).filter((r) => r.carb_ref_kg);
  const jfk = routes.find((r) => r.itineraire === "VOL_CDG_JFK");
  const circ = val.data?.validation_circuit || [];
  const coup = val.data?.validation_couplage || [];
  const blindViol = coup.reduce((s, r) => s + (r.sans_graphe_violations || 0), 0);
  const circGain = circ.length === 2 ? 100 * (circ[0].carburant_kg / circ[1].carburant_kg - 1) : null;
  const chart = routes.map((r) => ({ vol: r.od, ref: r.carb_ref_kg / 1000, opt: r.carb_opt_kg / 1000 }));

  return (
    <>
      <PageHero eyebrow="Graphe de connaissances et recherche opérationnelle"
        title="Des trajectoires plus sûres, plus sobres et à l'heure"
        subtitle="AeroNav croise les vents, les zones de conflit, les couvre-feux et les caractéristiques de chaque avion pour optimiser la route, la vitesse, les horaires et l'ordre des escales.">
        <div className="flex shrink-0 items-center gap-2">
          <Link to="/graph" className="btn-navy">Explorer le graphe</Link>
          <Link to="/routes" className="btn-primary">Optimiser un vol <ArrowRight size={15} /></Link>
        </div>
      </PageHero>

      <main className="space-y-5">
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Stat icon={MapPin} label="Aéroports réels" count={c.Airport} sub="OurAirports" />
          <Stat icon={Scale} label="Règles / contraintes" value={<><CountUp value={c.Regulation} /> / <CountUp value={c.Constraint} /></>} sub="explicites dans Neo4j" tone="flame" />
          <Stat icon={CloudSun} label="Zones météo" count={c.WeatherZone} sub={`${n0(c.WeatherScenario)} scénarios saisonniers`} tone="green" />
          <Stat icon={Waypoints} label="Waypoints" count={c.Waypoint} sub="grille de navigation 1°" tone="navy" />
        </div>

        <div className="grid gap-5 lg:grid-cols-3">
          <Card className="flex flex-col lg:col-span-2">
            <CardHeader title="Carburant par vol : route la plus courte contre route météo-optimale" subtitle={`Validation, saison ${settings.season} (tonnes)`} />
            <div className="min-h-[18rem] flex-1 px-3 pb-4">
              <ResponsiveContainer>
                <BarChart data={chart} barGap={4}>
                  <CartesianGrid stroke="#f4f4f5" vertical={false} />
                  <XAxis dataKey="vol" fontSize={12} tickLine={false} axisLine={false} tick={{ fill: "#71717a" }} />
                  <YAxis fontSize={12} tickLine={false} axisLine={false} tick={{ fill: "#71717a" }} />
                  <Tooltip cursor={{ fill: "rgba(24,24,27,0.04)" }} content={<ChartTooltip valueFormatter={(v) => `${n1(v)} t`} />} />
                  <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="ref" name="Distance minimale" fill="#d4d4d8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="opt" name="Météo-optimale" fill="#2c86c8" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <div className="grid gap-5">
            <Card className="p-5">
              <p className="flex items-center gap-2 text-[0.8125rem] text-zinc-500"><TrendingDown size={15} />Paris-CDG → New York-JFK</p>
              <p className="mt-2 text-3xl font-semibold tracking-tight text-zinc-900">{jfk ? <CountUp value={jfk.gain_carb_pct} format={(v) => `${n1(v)} %`} /> : "—"}</p>
              <p className="mt-1 text-sm text-zinc-500">de carburant avec la route météo-optimale</p>
            </Card>
            <Card className="p-5">
              <p className="flex items-center gap-2 text-[0.8125rem] text-zinc-500"><Compass size={15} />Ordonnancement des escales</p>
              <p className="mt-2 text-3xl font-semibold tracking-tight text-zinc-900">{circGain !== null ? <CountUp value={circGain} format={(v) => `${n1(v)} %`} /> : "—"}</p>
              <p className="mt-1 text-sm text-zinc-500">de carburant contre l'ordre du catalogue</p>
            </Card>
            <Card className="p-5">
              <p className="flex items-center gap-2 text-[0.8125rem] text-zinc-500"><Ban size={15} />Sans le graphe</p>
              <p className="mt-2 text-3xl font-semibold tracking-tight text-rose-600"><CountUp value={blindViol} /></p>
              <p className="mt-1 text-sm text-zinc-500">violations réglementaires produites par les mêmes solveurs privés des contraintes Neo4j</p>
            </Card>
          </div>
        </div>

        <section>
          <div className="mb-3 flex items-end justify-between">
            <h2 className="text-sm font-semibold text-zinc-900">Modules</h2>
            <p className="text-xs text-zinc-500">4 modèles de recherche opérationnelle couplés à Neo4j</p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {MODULES.map(({ to, icon: I, title, text }) => (
              <Link key={to} to={to} className="card card-hover group flex items-start gap-3 p-4">
                <div className="grid h-8 w-8 shrink-0 place-items-center rounded-md border border-zinc-200 text-zinc-600"><I size={16} /></div>
                <div className="flex-1">
                  <p className="text-sm font-medium text-zinc-900">{title}</p>
                  <p className="mt-0.5 text-[0.8125rem] text-zinc-500">{text}</p>
                </div>
                <ArrowRight size={15} className="mt-1 text-zinc-300 transition-colors group-hover:text-zinc-900" />
              </Link>
            ))}
          </div>
        </section>

        <Card>
          <CardHeader title="Comment fonctionne le couplage" subtitle={`Pile : ${STACK.join(" · ")}`} />
          <ol className="grid gap-px border-t border-zinc-200 bg-zinc-200 md:grid-cols-5">
            {STEPS.map(({ icon: I, title, text }, i) => (
              <li key={title} className="bg-white p-4">
                <div className="flex items-center gap-2 text-xs text-zinc-400">
                  <span className="font-medium tabular-nums">{String(i + 1).padStart(2, "0")}</span><I size={14} />
                </div>
                <p className="mt-2 text-sm font-medium text-zinc-900">{title}</p>
                <p className="mt-0.5 text-xs text-zinc-500">{text}</p>
              </li>
            ))}
          </ol>
        </Card>
      </main>
    </>
  );
}
