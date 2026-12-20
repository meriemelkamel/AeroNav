import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Search, Home, Plane, Route as RouteIcon, Clock3, Compass, Network, ShieldCheck, SlidersHorizontal, Snowflake, Sun, CornerDownLeft, ArrowRight } from "lucide-react";
import { useMeta } from "../lib/meta";
import { useSettings } from "../lib/settings";

// Palette de commandes (Ctrl/Cmd + K) : navigation rapide vers les pages, avions et itinéraires.
export default function CommandPalette({ open, onClose }) {
  const nav = useNavigate();
  const { meta } = useMeta();
  const { update, setOpen } = useSettings();
  const [q, setQ] = useState("");
  const [i, setI] = useState(0);
  const input = useRef(null);

  const items = useMemo(() => {
    const pages = [
      { group: "Pages", label: "Accueil", icon: Home, run: () => nav("/") },
      { group: "Pages", label: "Fiche avion", icon: Plane, run: () => nav("/aircraft") },
      { group: "Pages", label: "Routes et scénarios", icon: RouteIcon, run: () => nav("/routes") },
      { group: "Pages", label: "Rotation et horaires", icon: Clock3, run: () => nav("/rotation") },
      { group: "Pages", label: "Circuit d'escales", icon: Compass, run: () => nav("/circuit") },
      { group: "Pages", label: "Graphe de connaissances", icon: Network, run: () => nav("/graph") },
      { group: "Pages", label: "Validation", icon: ShieldCheck, run: () => nav("/validation") },
    ];
    const ac = (meta?.aircraft || []).map((a) => ({ group: "Avions", label: `${a.code} — ${a.name}`, icon: Plane, run: () => nav(`/aircraft/${a.code}`) }));
    const it = (meta?.itineraries || []).map((r) => ({
      group: "Itinéraires", label: r.name, hint: r.type, icon: r.type === "VOL" ? RouteIcon : r.type === "ROTATION" ? Clock3 : Compass,
      run: () => nav(r.type === "VOL" ? `/routes?route=${r.id}` : r.type === "ROTATION" ? "/rotation" : "/circuit"),
    }));
    const actions = [
      { group: "Actions", label: "Ouvrir les paramètres du scénario", icon: SlidersHorizontal, run: () => setOpen(true) },
      { group: "Actions", label: "Passer en conditions hivernales", icon: Snowflake, run: () => update({ season: "hiver" }) },
      { group: "Actions", label: "Passer en conditions estivales", icon: Sun, run: () => update({ season: "ete" }) },
    ];
    const all = [...pages, ...it, ...ac, ...actions];
    const s = q.toLowerCase().trim();
    return s ? all.filter((x) => `${x.label} ${x.group} ${x.hint || ""}`.toLowerCase().includes(s)) : all;
  }, [q, meta, nav, update, setOpen]);

  useEffect(() => { if (open) { setQ(""); setI(0); setTimeout(() => input.current?.focus(), 30); } }, [open]);
  useEffect(() => { setI(0); }, [q]);
  if (!open) return null;

  const exec = (x) => { x.run(); onClose(); };
  const onKey = (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setI((v) => Math.min(items.length - 1, v + 1)); }
    if (e.key === "ArrowUp") { e.preventDefault(); setI((v) => Math.max(0, v - 1)); }
    if (e.key === "Enter" && items[i]) exec(items[i]);
    if (e.key === "Escape") onClose();
  };
  let last = null;
  return (
    <div className="fixed inset-0 z-[1100] flex items-start justify-center p-4 pt-[12vh]">
      <div className="absolute inset-0 bg-zinc-900/20" onClick={onClose} />
      <div className="fade-in relative w-full max-w-xl overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-xl">
        <div className="flex items-center gap-3 border-b border-zinc-200 px-4 py-3">
          <Search size={16} className="text-zinc-400" />
          <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={onKey}
            placeholder="Rechercher une page, un avion, un itinéraire…" className="flex-1 bg-transparent text-sm outline-none placeholder:text-navy-700/40" />
          <kbd className="rounded border border-zinc-200 px-1.5 py-0.5 text-[0.625rem] font-medium text-zinc-500">Échap</kbd>
        </div>
        <div className="max-h-[50vh] overflow-y-auto p-2">
          {items.length === 0 && <p className="px-4 py-8 text-center text-sm text-navy-700/50">Aucun résultat</p>}
          {items.map((x, k) => {
            const header = x.group !== last ? <p key={`g${k}`} className="px-3 pb-1 pt-3 text-[0.625rem] font-semibold uppercase tracking-[0.1em] text-navy-700/45">{x.group}</p> : null;
            last = x.group;
            const I = x.icon;
            return (
              <div key={`${x.group}${x.label}`}>
                {header}
                <button onMouseEnter={() => setI(k)} onClick={() => exec(x)}
                  className={`flex w-full items-center gap-3 rounded-md px-3 py-2 text-left text-sm transition-colors ${k === i ? "bg-zinc-100 text-zinc-900" : "text-zinc-700"}`}>
                  <I size={15} className="text-zinc-500" />
                  <span className="flex-1 truncate">{x.label}</span>
                  {k === i ? <CornerDownLeft size={14} className="text-zinc-400" /> : <ArrowRight size={14} className="text-zinc-300" />}
                </button>
              </div>
            );
          })}
        </div>
        <div className="flex items-center gap-4 border-t border-zinc-200 px-4 py-2 text-[0.6875rem] text-zinc-400">
          <span>↑ ↓ naviguer</span><span>Entrée ouvrir</span><span className="ml-auto">AeroNav</span>
        </div>
      </div>
    </div>
  );
}
