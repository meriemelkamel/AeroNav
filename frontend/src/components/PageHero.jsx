import { useLocation } from "react-router-dom";

// En-tête de page : petit rappel du modèle, titre, description ; actions éventuelles à droite.
export default function PageHero({ eyebrow, title, subtitle, children }) {
  const { pathname } = useLocation();
  return (
    <header className="page-heading">
      <div className="max-w-3xl">
        {eyebrow && <p className="mb-1 text-xs font-medium text-zinc-500">{eyebrow}</p>}
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-900">{title}</h1>
        {subtitle && <p className="mt-1.5 text-sm leading-relaxed text-zinc-500">{subtitle}</p>}
      </div>
      {pathname === "/circuit" && <img className="hidden rounded-xl object-cover lg:block" width="152" height="86" style={{ aspectRatio: "16/9" }} loading="lazy" alt="" src="/images/aeronav/module_circuit_mediterranean.png" />}
      {children}
    </header>
  );
}

export function PageBody({ children }) {
  return <main className="space-y-5">{children}</main>;
}
