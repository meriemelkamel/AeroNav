import { createContext, useCallback, useContext, useState } from "react";
import { CheckCircle2, XCircle, Info, X } from "lucide-react";

// Notifications éphémères (enregistrements dans Neo4j, erreurs...).
const Ctx = createContext(() => {});
const ICONS = { success: CheckCircle2, error: XCircle, info: Info };
const TONES = { success: "text-emerald-500", error: "text-rose-500", info: "text-sky-500" };

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((title, { type = "success", text = "" } = {}) => {
    const id = Math.random().toString(36).slice(2);
    setItems((x) => [...x, { id, title, text, type }]);
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), 5000);
  }, []);
  return (
    <Ctx.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed right-4 top-20 z-[1200] flex w-[360px] max-w-[calc(100vw-2rem)] flex-col gap-2">
        {items.map((t) => {
          const I = ICONS[t.type];
          return (
            <div key={t.id} className="toast-in pointer-events-auto flex items-start gap-3 rounded-2xl bg-white/90 p-4 shadow-[0_20px_40px_-16px_rgba(13,24,73,.45)] ring-1 ring-sky-100 backdrop-blur-xl">
              <I size={20} className={`mt-0.5 shrink-0 ${TONES[t.type]}`} />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-navy-900">{t.title}</p>
                {t.text && <p className="mt-0.5 text-xs text-navy-700/60">{t.text}</p>}
              </div>
              <button className="text-navy-700/40 hover:text-navy-900" onClick={() => setItems((x) => x.filter((y) => y.id !== t.id))}><X size={16} /></button>
            </div>
          );
        })}
      </div>
    </Ctx.Provider>
  );
}

export const useToast = () => useContext(Ctx);
