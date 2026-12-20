import { ShieldCheck, Ban, Route as RouteIcon, Clock3, Compass, Snowflake, Sun } from "lucide-react";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from "recharts";
import { api } from "../lib/api";
import { useSettings } from "../lib/settings";
import { useAsync } from "../lib/useAsync";
import { n0, n1 } from "../lib/format";
import PageHero, { PageBody } from "../components/PageHero";
import { Card, CardHeader, Table, Loading, ErrorBox, Badge, Segmented, Empty, ChartTooltip } from "../components/ui";

const num = (v) => (typeof v === "number" ? (Number.isInteger(v) ? n0(v) : n1(v)) : v ?? "—");
const autoCols = (rows, labels = {}) => Object.keys(rows[0] || {}).map((k) => ({ key: k, label: labels[k] || k.replaceAll("_", " "), render: num, align: typeof rows[0][k] === "number" ? "right" : undefined, wrap: k === "detail" }));

export default function Validation() {
  const { settings, update } = useSettings();
  const v = useAsync(() => api.validation(settings.season), [settings.season]);
  const d = v.data;
  const coup = d?.validation_couplage || [];
  return (
    <>
      <PageHero icon={ShieldCheck} eyebrow="Validation" title="Cas réalistes et intérêt du couplage graphe + RO"
        subtitle="Les mêmes solveurs, avec puis sans les contraintes issues de Neo4j ; gains des modèles sur 5 vols, une rotation et un circuit.">
        <Segmented value={settings.season} onChange={(season) => update({ season })}
          options={[{ value: "hiver", label: "Hiver", icon: Snowflake }, { value: "ete", label: "Été", icon: Sun }]} />
      </PageHero>
      <PageBody>
        <ErrorBox error={v.error} />
        {v.loading && <Card><Loading label="Chargement" /></Card>}
        {d && !coup.length && <Card><Empty title="Pas encore de résultats" text={`Lancez python scripts/run_experiments.py --season ${settings.season}`} /></Card>}
        {coup.length > 0 && (
          <div className="grid gap-6 lg:grid-cols-5">
            <Card className="lg:col-span-2">
              <CardHeader icon={Ban} title="Violations réglementaires" subtitle="Sans le graphe / avec le graphe" />
              <div className="h-80 p-4">
                <ResponsiveContainer>
                  <BarChart data={coup.map((c) => ({ cas: c.cas.replace("VOL_", "").replace("_min", ""), sans: c.sans_graphe_violations, avec: c.avec_graphe_violations }))} layout="vertical" margin={{ left: 30 }}>
                    <CartesianGrid stroke="#f4f4f5" horizontal={false} />
                    <XAxis type="number" allowDecimals={false} fontSize={12} />
                    <YAxis type="category" dataKey="cas" width={110} fontSize={11} />
                    <Tooltip cursor={{ fill: "rgba(24,24,27,0.04)" }} content={<ChartTooltip />} />
                    <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="sans" name="Sans graphe" fill="#f97316" radius={[0, 4, 4, 0]} />
                    <Bar dataKey="avec" name="Avec graphe" fill="#2c86c8" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
            <Card className="lg:col-span-3">
              <CardHeader icon={ShieldCheck} title="Couplage graphe de connaissances + RO" subtitle="Le graphe apporte les contraintes, la RO l'optimalité" />
              <Table maxHeight={340} rows={coup} columns={[
                { key: "experience", label: "Expérience", render: (x) => <Badge>{x}</Badge> },
                { key: "cas", label: "Cas" },
                { key: "sans_graphe_violations", label: "Violations sans", align: "right", render: (x) => <span className={x ? "font-bold text-red-600" : ""}>{n0(x)}</span> },
                { key: "avec_graphe_violations", label: "Violations avec", align: "right", render: n0 },
                { key: "sans_graphe_cout_eur", label: "Coût sans (€)", align: "right", render: n0 },
                { key: "avec_graphe_cout_eur", label: "Coût avec (€)", align: "right", render: n0 },
                { key: "detail", label: "Détail", wrap: true },
              ]} />
            </Card>
          </div>
        )}
        {d?.validation_routes?.length > 0 && (
          <Card><CardHeader icon={RouteIcon} title="Modèle 1 — routage météo-optimal" subtitle="Gains par rapport à la route de distance minimale" /><Table rows={d.validation_routes} columns={autoCols(d.validation_routes)} /></Card>
        )}
        {d?.validation_rotation?.length > 0 && (
          <Card><CardHeader icon={Clock3} title="Modèle 2 — rotation A320" subtitle="Optimisé vs Mach fixe pour différents aléas" /><Table rows={d.validation_rotation} columns={autoCols(d.validation_rotation)} /></Card>
        )}
        {d?.validation_circuit?.length > 0 && (
          <Card><CardHeader icon={Compass} title="Modèle 3 — circuit d'escales" subtitle="Ordre optimisé vs ordre du catalogue" /><Table rows={d.validation_circuit} columns={autoCols(d.validation_circuit)} /></Card>
        )}
      </PageBody>
    </>
  );
}
