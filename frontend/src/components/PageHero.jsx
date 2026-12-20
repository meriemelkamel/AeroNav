// En-tête de page : petit rappel du modèle, titre, description ; actions éventuelles à droite.
export default function PageHero({ eyebrow, title, subtitle, children }) {
  return (
    <header className="flex flex-col gap-4 pb-6 pt-2 lg:flex-row lg:items-end lg:justify-between">
      <div className="max-w-3xl">
        {eyebrow && <p className="mb-1 text-xs font-medium text-zinc-500">{eyebrow}</p>}
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-900">{title}</h1>
        {subtitle && <p className="mt-1.5 text-sm leading-relaxed text-zinc-500">{subtitle}</p>}
      </div>
      {children}
    </header>
  );
}

export function PageBody({ children }) {
  return <main className="space-y-5">{children}</main>;
}
