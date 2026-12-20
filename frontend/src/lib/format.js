const nf0 = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
const nf2 = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2, minimumFractionDigits: 2 });

export const n0 = (v) => (v === null || v === undefined || Number.isNaN(v) ? "—" : nf0.format(v));
export const n1 = (v) => (v === null || v === undefined || Number.isNaN(v) ? "—" : nf1.format(v));
export const n2 = (v) => (v === null || v === undefined || Number.isNaN(v) ? "—" : nf2.format(v));
export const signed = (v, f = n0) => (v === null || v === undefined ? "—" : `${v > 0 ? "+" : ""}${f(v)}`);
export const tonnes = (kg) => (kg === null || kg === undefined ? "—" : `${n1(kg / 1000)} t`);
export const hm = (min) => {
  if (min === null || min === undefined) return "—";
  const h = Math.floor(min / 60);
  const m = Math.round(min % 60);
  return `${h} h ${String(m).padStart(2, "0")}`;
};
export const SEVERITY = {
  0: { label: "Information", cls: "bg-sky-50 text-sky-700 ring-sky-200" },
  1: { label: "Faible", cls: "bg-amber-50 text-amber-700 ring-amber-200" },
  2: { label: "Modérée", cls: "bg-orange-50 text-orange-700 ring-orange-200" },
  3: { label: "Forte", cls: "bg-red-50 text-red-700 ring-red-200" },
};
export const SEV_COLORS = { 1: "#f2c94c", 2: "#f2994a", 3: "#b91c1c" };
export const ROUTE_COLORS = ["#0d1849", "#1662f5", "#ff6a3d", "#16a34a", "#9333ea", "#0891b2", "#be185d"];
