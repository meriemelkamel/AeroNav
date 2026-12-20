import { NavLink, Outlet, Link, useLocation } from "react-router-dom";
import {
  Plane, Home, Route as RouteIcon, Clock3, Compass, Network, ShieldCheck, SlidersHorizontal, Database,
  X, Snowflake, Sun, RotateCcw, CloudLightning, Menu, Search, ChevronRight,
} from "lucide-react";
import { useEffect, useState } from "react";
import CommandPalette from "./CommandPalette";
import { useSettings } from "../lib/settings";
import { useMeta } from "../lib/meta";
import { Field, Segmented, Toggle } from "./ui";

const NAV = [
  { group: "Vue d'ensemble", items: [{ to: "/", label: "Accueil", icon: Home, end: true }] },
  { group: "Modèles", items: [
    { to: "/routes", label: "Routes", icon: RouteIcon, hint: "M1" },
    { to: "/rotation", label: "Rotation", icon: Clock3, hint: "M2" },
    { to: "/circuit", label: "Circuit", icon: Compass, hint: "M3" },
  ] },
  { group: "Données", items: [
    { to: "/aircraft", label: "Avions", icon: Plane },
    { to: "/graph", label: "Graphe", icon: Network },
  ] },
  { group: "Analyse", items: [{ to: "/validation", label: "Validation", icon: ShieldCheck }] },
];
const LABELS = Object.fromEntries(NAV.flatMap((g) => g.items.map((i) => [i.to, i.label])));

export function Logo() {
  return (
    <Link to="/" className="flex items-center gap-2 px-1">
      <img src="/logo-mark.png" alt="" className="h-9 w-9 object-contain" />
      <span className="text-[1.0625rem] font-bold tracking-tight"><span className="text-brand-900">Aero</span><span className="text-brand-500">Nav</span></span>
    </Link>
  );
}

function ConnectionPill() {
  const { health, error } = useMeta();
  const ok = health && !error;
  return (
    <div className="hidden h-8 items-center gap-2 rounded-md border border-zinc-200 px-2.5 text-xs text-zinc-600 md:flex"
      title={error ? String(error.message || "") : ""}>
      <span className={`h-1.5 w-1.5 rounded-full ${ok ? "bg-emerald-500" : error ? "bg-red-500" : "bg-amber-400"}`} />
      {ok ? "En ligne" : error ? "Hors ligne" : "Connexion…"}
    </div>
  );
}

function Sidebar({ onNavigate }) {
  return (
    <div className="flex h-full flex-col">
      <div className="flex h-14 items-center px-3"><Logo /></div>
      <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-3">
        {NAV.map((g) => (
          <div key={g.group}>
            <p className="mb-1 px-2 text-[0.6875rem] font-medium uppercase tracking-wide text-zinc-400">{g.group}</p>
            {g.items.map(({ to, label, icon: I, end, hint }) => (
              <NavLink key={to} to={to} end={end} onClick={onNavigate}
                className={({ isActive }) => `flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm transition-colors ${isActive ? "bg-brand-50 font-medium text-brand-900 [&_svg]:text-brand-500" : "text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900"}`}>
                <I size={16} strokeWidth={1.8} />
                <span className="flex-1">{label}</span>
                {hint && <span className="text-[0.625rem] font-medium text-zinc-400">{hint}</span>}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <div className="border-t border-zinc-200 px-5 py-4 text-[0.6875rem] leading-relaxed text-zinc-400">
        Neo4j · NetworkX · OR-Tools
      </div>
    </div>
  );
}

function Breadcrumb() {
  const loc = useLocation();
  const parts = loc.pathname.split("/").filter(Boolean);
  const base = parts.length ? `/${parts[0]}` : "/";
  return (
    <div className="flex items-center gap-1.5 text-[0.8125rem] text-zinc-500">
      <Link to="/" className="hover:text-zinc-900">AeroNav</Link>
      <ChevronRight size={13} className="text-zinc-300" />
      {parts.length > 1 ? (
        <>
          <Link to={base} className="hover:text-zinc-900">{LABELS[base]}</Link>
          <ChevronRight size={13} className="text-zinc-300" />
          <span className="font-medium text-zinc-900">{decodeURIComponent(parts[1])}</span>
        </>
      ) : <span className="font-medium text-zinc-900">{LABELS[base] || "Accueil"}</span>}
    </div>
  );
}

function SettingsDrawer() {
  const { settings, update, reset, open, setOpen } = useSettings();
  const { meta } = useMeta();
  if (!open) return null;
  const rules = meta?.switchable_rules || [];
  const toggleRule = (id, active) =>
    update({ disabled: active ? settings.disabled.filter((d) => d !== id) : [...settings.disabled, id] });
  const num = (k) => ({ value: settings[k], onChange: (e) => update({ [k]: Number(e.target.value) }) });
  return (
    <div className="fixed inset-0 z-[1000] flex justify-end">
      <div className="absolute inset-0 bg-zinc-900/20" onClick={() => setOpen(false)} />
      <aside className="toast-in relative flex h-full w-full max-w-md flex-col border-l border-zinc-200 bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-zinc-200 px-6 py-4">
          <div><p className="text-sm font-semibold text-zinc-900">Paramètres du scénario</p><p className="text-xs text-zinc-500">Appliqués à tous les modèles</p></div>
          <button onClick={() => setOpen(false)} className="rounded-md p-1.5 text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900"><X size={18} /></button>
        </div>
        <div className="flex-1 space-y-6 overflow-y-auto p-6">
          <div>
            <span className="label">Conditions météorologiques et climatiques</span>
            <Segmented value={settings.season} onChange={(season) => update({ season })}
              options={[{ value: "hiver", label: "Hiver", icon: Snowflake }, { value: "ete", label: "Été", icon: Sun }]} />
            <p className="mt-2 text-xs text-zinc-500">
              {meta?.seasons?.find((s) => s.season === settings.season)?.description}
            </p>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Kérosène (€/kg)"><input type="number" step="0.05" className="input" {...num("fuel_price")} /></Field>
            <Field label="CO₂ EU ETS (€/t)"><input type="number" step="5" className="input" {...num("co2_price")} /></Field>
            <Field label="Coût horaire (€/min)"><input type="number" step="5" className="input" {...num("time_cost")} /></Field>
            <Field label="Coût retard (€/min)"><input type="number" step="10" className="input" {...num("delay_cost")} /></Field>
          </div>
          <div>
            <span className="label">Sécurité</span>
            <div className="flex items-center gap-2"><CloudLightning size={16} className="text-zinc-500" />
              <div className="flex-1"><Toggle checked={settings.avoid_cb} onChange={(avoid_cb) => update({ avoid_cb })} label="Éviter les orages (contrainte dure)" /></div>
            </div>
          </div>
          <div>
            <span className="label">Règles actives (contraintes dures du graphe)</span>
            <div className="divide-y divide-zinc-100 rounded-lg border border-zinc-200 px-3">
              {rules.map((r) => (
                <Toggle key={r.id} checked={!settings.disabled.includes(r.id)} onChange={(a) => toggleRule(r.id, a)} label={r.name} />
              ))}
            </div>
          </div>
        </div>
        <div className="flex gap-2 border-t border-zinc-200 p-4">
          <button className="btn-navy flex-1" onClick={reset}><RotateCcw size={15} />Réinitialiser</button>
          <button className="btn-primary flex-1" onClick={() => setOpen(false)}>Appliquer</button>
        </div>
      </aside>
    </div>
  );
}

export default function Layout() {
  const { setOpen, settings } = useSettings();
  const [mobile, setMobile] = useState(false);
  const [palette, setPalette] = useState(false);
  const loc = useLocation();
  useEffect(() => {
    const onKey = (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette((v) => !v); } };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  useEffect(() => { window.scrollTo({ top: 0 }); setMobile(false); }, [loc.pathname]);
  return (
    <div className="min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-[900] hidden w-60 border-r border-zinc-200 bg-white lg:block">
        <Sidebar />
      </aside>
      {mobile && (
        <div className="fixed inset-0 z-[1000] lg:hidden">
          <div className="absolute inset-0 bg-zinc-900/20" onClick={() => setMobile(false)} />
          <aside className="toast-in relative h-full w-64 border-r border-zinc-200 bg-white"><Sidebar onNavigate={() => setMobile(false)} /></aside>
        </div>
      )}
      <div className="lg:pl-60">
        <header className="sticky top-0 z-[800] flex h-14 items-center gap-3 border-b border-zinc-200 bg-white/95 px-4 backdrop-blur sm:px-6">
          <button className="rounded-md p-1.5 text-zinc-600 hover:bg-zinc-100 lg:hidden" onClick={() => setMobile(true)} aria-label="Menu"><Menu size={18} /></button>
          <button onClick={() => setPalette(true)}
            className="flex h-8 w-full max-w-xs items-center gap-2 rounded-md border border-zinc-200 px-2.5 text-[0.8125rem] text-zinc-400 transition-colors hover:border-zinc-300">
            <Search size={14} /><span className="flex-1 text-left">Rechercher…</span>
            <kbd className="rounded border border-zinc-200 px-1.5 text-[0.625rem] font-medium text-zinc-500">Ctrl K</kbd>
          </button>
          <div className="ml-auto flex items-center gap-2">
            <ConnectionPill />
            <button onClick={() => setOpen(true)} className="btn-navy h-8 px-2.5 text-[0.8125rem]" title="Paramètres du scénario">
              {settings.season === "hiver" ? <Snowflake size={14} /> : <Sun size={14} />}
              <span className="hidden sm:inline">{settings.season === "hiver" ? "Hiver" : "Été"}</span>
              <span className="hidden h-4 w-px bg-zinc-200 sm:block" />
              <SlidersHorizontal size={14} className="text-zinc-500" /><span className="hidden sm:inline">Paramètres</span>
            </button>
          </div>
        </header>
        <div className="border-b border-zinc-200 bg-white px-4 py-2.5 sm:px-6"><Breadcrumb /></div>
        <div key={loc.pathname} className="page-enter mx-auto max-w-[1760px] px-4 py-6 sm:px-6"><Outlet /></div>
        <footer className="mx-auto flex max-w-[1760px] flex-wrap items-center justify-between gap-3 px-4 pb-8 text-xs text-zinc-400 sm:px-6">
          <span>AeroNav — graphe de connaissances Neo4j et recherche opérationnelle (NetworkX, OR-Tools).</span>
          <span>Données : OurAirports, OpenAP ; fond de carte Natural Earth ; météo de scénario.</span>
        </footer>
      </div>
      <SettingsDrawer />
      <CommandPalette open={palette} onClose={() => setPalette(false)} />
    </div>
  );
}
