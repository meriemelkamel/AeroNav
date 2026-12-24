import { Link } from "react-router-dom";
import { ArrowRight, Compass, Database, Workflow, Cpu, LayoutDashboard, TrendingDown, Ban } from "lucide-react";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend } from "recharts";
import { useMeta } from "../lib/meta";
import { useSettings } from "../lib/settings";
import { useAsync } from "../lib/useAsync";
import { api } from "../lib/api";
import { n1 } from "../lib/format";
import { Card, Loading, ErrorBox, CountUp, ChartTooltip, CardHeader } from "../components/ui";

const MODULES = [
  ["routes", "Routes", "Comparer les trajectoires selon la météo, le coût et la consommation sur le front de Pareto.", "module_routes_atlantic"],
  ["rotation", "Rotation", "Ajuster la vitesse pour économiser du carburant et respecter les horaires et couvre-feux.", "module_rotation_airport"],
  ["circuit", "Circuit", "Ordonner les escales en fonction des créneaux disponibles à chaque aéroport.", "module_circuit_mediterranean"],
];
const RESOURCES = [
  ["aircraft", "Avions", "Fiches techniques et aéroports compatibles", "fleet_aircraft_apron"],
  ["graph", "Graphe", "Explorer les règles et les contraintes transmises aux solveurs"],
  ["validation", "Validation", "Comparer les résultats avec et sans graphe", "validation_operations"],
];

function Entries({ items, compact = false }) {
  return (
    <div className={compact ? "entries resources" : "entries"}>
      {items.map(([path, title, description, image]) => (
        <Link key={path} to={`/${path}`} className="card">
          {image && <img loading="lazy" alt="" src={`/images/aeronav/${image}.png`} />}
          <div>
            <h3>{title}<ArrowRight size={18} /></h3>
            <p>{description}</p>
          </div>
        </Link>
      ))}
    </div>
  );
}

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
      <main className="dashboard">
        <header className="flight">
          <img src="/images/aeronav/hero_alpine_flight.png" fetchPriority="high" alt="" />
          <h1>Optimiser la navigation aérienne</h1>
          <p>La recherche opérationnelle intègre la météo et les règles de vol au calcul des trajectoires et des horaires.</p>
          <div className="flex flex-wrap gap-3">
            <Link to="/routes" className="btn">Planifier une route <ArrowRight size={16} /></Link>
            <Link to="/validation" className="btn">Voir la validation</Link>
          </div>
        </header>
        <dl className="figures card">
          {[
            ["Aéroports", c.Airport], ["Avions", c.Aircraft], ["Réglementations", c.Regulation],
            ["Contraintes", c.Constraint], ["Zones météo", c.WeatherZone], ["Points de passage", c.Waypoint],
          ].map(([label, value]) => (
            <div key={label}><dt>{label}</dt><dd><CountUp value={value} /></dd></div>
          ))}
        </dl>
        <section>
          <h2>Planification des vols</h2>
          <Entries items={MODULES} />
        </section>
        <section>
          <h2>Données et validation</h2>
          <Entries items={RESOURCES} compact />
        </section>
        <section>
          <h2>Résultats de validation · {settings.season === "ete" ? "Été" : "Hiver"}</h2>
          {val.loading ? <Loading /> : val.error ? <ErrorBox error={val.error} /> : (
          <div className="grid gap-5 lg:grid-cols-3">
          <Card className="flex flex-col lg:col-span-2">
            <CardHeader title="Carburant par vol : route la plus courte contre route météo-optimale" subtitle={`Carburant en tonnes`} />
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
              <p className="mt-1 text-sm text-zinc-500">de carburant par rapport à la route la plus courte</p>
            </Card>
            <Card className="p-5">
              <p className="flex items-center gap-2 text-[0.8125rem] text-zinc-500"><Compass size={15} />Ordonnancement des escales</p>
              <p className="mt-2 text-3xl font-semibold tracking-tight text-zinc-900">{circGain !== null ? <CountUp value={circGain} format={(v) => `${n1(v)} %`} /> : "—"}</p>
              <p className="mt-1 text-sm text-zinc-500">de carburant contre l'ordre du catalogue</p>
            </Card>
            <Card className="p-5">
              <p className="flex items-center gap-2 text-[0.8125rem] text-zinc-500"><Ban size={15} />Sans le graphe</p>
              <p className="mt-2 text-3xl font-semibold tracking-tight text-rose-600"><CountUp value={coup.length ? blindViol : null} /></p>
              <p className="mt-1 text-sm text-zinc-500">violations réglementaires produites par les mêmes solveurs privés des contraintes Neo4j</p>
            </Card>
          </div>
        </div>

          )}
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
