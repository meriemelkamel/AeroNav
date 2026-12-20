import { useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, CircleSlash, Info, MinusCircle, Euro, XCircle, Eye, ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { SEVERITY } from "../lib/format";

export function Card({ className = "", hover = false, children, ...p }) {
  return <div className={`card ${hover ? "card-hover" : ""} ${className}`} {...p}>{children}</div>;
}

// Nombre animé (compteur) : anime la transition entre deux valeurs numériques.
export function CountUp({ value, format = (v) => Math.round(v).toLocaleString("fr-FR"), duration = 900 }) {
  const [shown, setShown] = useState(typeof value === "number" ? 0 : value);
  const from = useRef(0);
  useEffect(() => {
    if (typeof value !== "number" || Number.isNaN(value)) { setShown(value); return undefined; }
    const start = performance.now(), a = from.current;
    let raf;
    const tick = (t) => {
      const k = Math.min(1, (t - start) / duration), e = 1 - Math.pow(1 - k, 3);
      setShown(a + (value - a) * e);
      if (k < 1) raf = requestAnimationFrame(tick); else from.current = value;
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, duration]);
  return <>{typeof shown === "number" ? format(shown) : shown ?? "—"}</>;
}

// En-tête de carte : titre + sous-titre, action éventuelle à droite (l'icône est volontairement omise).
export function CardHeader({ title, subtitle, right }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 px-5 pb-3 pt-4">
      <div className="min-w-0">
        <h3 className="text-sm font-semibold text-zinc-900">{title}</h3>
        {subtitle && <p className="mt-0.5 text-xs text-zinc-500">{subtitle}</p>}
      </div>
      {right}
    </div>
  );
}

// Indicateur : libellé en haut à gauche, pictogramme teinté en haut à droite, valeur, tendance.
const TONES = {
  sky: "bg-brand-50 text-brand-600", green: "bg-teal-50 text-teal-700", flame: "bg-orange-50 text-orange-700",
  navy: "bg-indigo-50 text-indigo-700", red: "bg-rose-50 text-rose-700",
};
export function Stat({ icon: Icon, label, value, count, format, sub, delta, good, tone = "sky" }) {
  const d = String(delta ?? "").trim();
  const Trend = d.startsWith("-") || d.startsWith("−") ? ArrowDownRight : d.startsWith("+") ? ArrowUpRight : Minus;
  return (
    <Card className="p-4">
      <div className="flex items-start justify-between gap-3">
        <p className="truncate pt-0.5 text-[0.8125rem] text-zinc-500">{label}</p>
        {Icon && <div className={`grid h-7 w-7 shrink-0 place-items-center rounded-md ${TONES[tone] || TONES.sky}`}><Icon size={15} /></div>}
      </div>
      <p className="mt-2 truncate text-2xl font-semibold tracking-tight text-zinc-900">
        {count !== undefined ? <CountUp value={count} format={format} /> : value}
      </p>
      {(sub || delta) && (
        <div className="mt-1.5 flex items-center gap-1.5 text-xs">
          {delta && (
            <span className={`inline-flex shrink-0 items-center gap-0.5 whitespace-nowrap font-medium ${good === undefined ? "text-zinc-600" : good ? "text-emerald-600" : "text-rose-600"}`}>
              <Trend size={13} />{delta}
            </span>
          )}
          {sub && <span className="truncate text-zinc-500">{sub}</span>}
        </div>
      )}
    </Card>
  );
}

export function Badge({ children, className = "bg-zinc-50 text-zinc-700 ring-zinc-200" }) {
  return <span className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${className}`}>{children}</span>;
}

const STATUS = {
  conforme: { label: "Conforme", icon: CheckCircle2, cls: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  non_conforme: { label: "Non conforme", icon: XCircle, cls: "bg-red-50 text-red-700 ring-red-200" },
  autre_modele: { label: "Autre modèle", icon: Info, cls: "bg-blue-50 text-blue-700 ring-blue-200" },
  desactivee: { label: "Désactivée", icon: CircleSlash, cls: "bg-slate-100 text-slate-600 ring-slate-200" },
  a_surveiller: { label: "À surveiller", icon: Eye, cls: "bg-amber-50 text-amber-700 ring-amber-200" },
  cout: { label: "Coût appliqué", icon: Euro, cls: "bg-indigo-50 text-indigo-700 ring-indigo-200" },
  non_applicable: { label: "Non applicable", icon: MinusCircle, cls: "bg-slate-100 text-slate-600 ring-slate-200" },
};

export function StatusBadge({ status }) {
  const s = STATUS[status] || { label: status, icon: Info, cls: "bg-slate-100 text-slate-600 ring-slate-200" };
  const I = s.icon;
  return <Badge className={s.cls}><I size={13} />{s.label}</Badge>;
}

export function SeverityBadge({ level }) {
  const s = SEVERITY[level] ?? SEVERITY[0];
  return <Badge className={s.cls}><AlertTriangle size={12} />{s.label}</Badge>;
}

export function Loading({ label = "Calcul en cours", rows = 4 }) {
  return (
    <div className="space-y-3 p-6" aria-busy="true">
      <div className="flex items-center gap-2 text-sm text-zinc-500">
        <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-zinc-300 border-t-zinc-700" />{label}…
      </div>
      <div className="skeleton h-5 w-1/3" />
      {Array.from({ length: rows }).map((_, i) => <div key={i} className="skeleton h-10" style={{ width: `${100 - i * 8}%` }} />)}
    </div>
  );
}

export function SkeletonGrid({ n = 4, h = "h-24" }) {
  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      {Array.from({ length: n }).map((_, i) => <div key={i} className={`skeleton rounded-xl ${h}`} />)}
    </div>
  );
}

export function ErrorBox({ error }) {
  if (!error) return null;
  return (
    <div className="fade-in flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
      <XCircle size={18} className="mt-0.5 shrink-0" />
      <div><p className="font-semibold">Erreur</p><p>{String(error.message || error)}</p></div>
    </div>
  );
}

export function Empty({ icon: Icon = Info, title, text }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-6 py-8 text-center">
      <div className="grid h-10 w-10 place-items-center rounded-lg border border-zinc-200 text-zinc-500"><Icon size={18} /></div>
      <p className="text-sm font-medium text-zinc-900">{title}</p>
      {text && <p className="max-w-md text-sm text-zinc-500">{text}</p>}
    </div>
  );
}

export function Field({ label, children, hint }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-[0.6875rem] text-zinc-500">{hint}</span>}
    </label>
  );
}

export function Select({ value, onChange, options, className = "" }) {
  return (
    <select className={`input ${className}`} value={value ?? ""} onChange={(e) => onChange(e.target.value)}>
      {options.map((o) => (
        <option key={o.value} value={o.value}>{o.label}</option>
      ))}
    </select>
  );
}

export function Toggle({ checked, onChange, label }) {
  return (
    <button type="button" onClick={() => onChange(!checked)} className="flex w-full items-center justify-between gap-3 py-1.5 text-left">
      <span className="text-sm text-zinc-800">{label}</span>
      <span className={`relative h-5 w-9 shrink-0 rounded-full transition-colors ${checked ? "bg-brand-500" : "bg-zinc-200"}`}>
        <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow-sm transition-all ${checked ? "left-[18px]" : "left-0.5"}`} />
      </span>
    </button>
  );
}

export function Segmented({ value, onChange, options }) {
  return (
    <div className="inline-flex rounded-lg bg-zinc-100 p-0.5">
      {options.map((o) => {
        const I = o.icon;
        return (
          <button key={o.value} type="button" onClick={() => onChange(o.value)}
            className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${value === o.value ? "bg-white text-brand-900 shadow-sm" : "text-zinc-500 hover:text-zinc-900"}`}>
            {I && <I size={14} />}{o.label}
          </button>
        );
      })}
    </div>
  );
}

export function Range({ label, value, onChange, min = 0, max = 1, step = 0.05, format = (v) => v }) {
  return (
    <div>
      <div className="mb-1 flex items-center justify-between">
        <span className="label mb-0">{label}</span>
        <span className="text-xs font-medium tabular-nums text-zinc-900">{format(value)}</span>
      </div>
      <input type="range" className="w-full" min={min} max={max} step={step} value={value}
        style={{ "--p": `${(100 * (value - min)) / (max - min || 1)}%` }} onChange={(e) => onChange(Number(e.target.value))} />
    </div>
  );
}

// Tableau générique : columns = [{ key, label, render?, align? }]
export function Table({ columns, rows, maxHeight = 420, empty = "Aucune donnée" }) {
  if (!rows?.length) return <p className="px-5 py-6 text-sm text-zinc-500">{empty}</p>;
  return (
    <div className="overflow-auto" style={{ maxHeight }}>
      <table className="min-w-full">
        <thead className="sticky top-0 z-10 bg-zinc-50">
          <tr className="border-y border-zinc-200">
            {columns.map((c) => <th key={c.key} className={`th ${c.align === "right" ? "text-right" : ""}`}>{c.label}</th>)}
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100">
          {rows.map((r, i) => (
            <tr key={i} className="transition-colors hover:bg-zinc-50">
              {columns.map((c) => (
                <td key={c.key} className={`td ${c.align === "right" ? "text-right tabular-nums" : ""} ${c.wrap ? "min-w-[260px] max-w-[460px] whitespace-normal" : ""}`}>
                  {c.render ? c.render(r[c.key], r) : r[c.key] === null || r[c.key] === undefined ? "—" : String(r[c.key])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="flex flex-wrap gap-5 border-b border-zinc-200 px-5">
      {tabs.map((t) => {
        const I = t.icon;
        return (
          <button key={t.value} onClick={() => onChange(t.value)}
            className={`-mb-px flex items-center gap-1.5 border-b-2 py-2.5 text-sm font-medium transition-colors ${value === t.value ? "border-brand-500 text-brand-900" : "border-transparent text-zinc-500 hover:text-zinc-900"}`}>
            {I && <I size={14} />}{t.label}
          </button>
        );
      })}
    </div>
  );
}

// Infobulle des graphiques (Recharts)
export function ChartTooltip({ active, payload, label, labelFormatter = (l) => l, valueFormatter = (v) => v }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs text-zinc-900 shadow-md">
      {label !== undefined && <p className="mb-1 font-medium text-zinc-500">{labelFormatter(label)}</p>}
      {payload.map((p) => (
        <p key={p.dataKey || p.name} className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full" style={{ background: p.color || p.fill }} />
          <span className="text-zinc-500">{p.name}</span><span className="ml-auto pl-3 font-medium tabular-nums">{valueFormatter(p.value, p.name)}</span>
        </p>
      ))}
    </div>
  );
}
