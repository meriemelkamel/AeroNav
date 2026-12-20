import { createContext, useContext, useEffect, useState } from "react";

// Paramètres globaux du scénario (saison, prix, règles actives), partagés par toutes les pages.
const DEFAULTS = { season: "hiver", fuel_price: 0.8, co2_price: 75, time_cost: 35, delay_cost: 100, disabled: [], avoid_cb: true };
const Ctx = createContext(null);

export function SettingsProvider({ children }) {
  const [settings, setSettings] = useState(() => {
    try {
      return { ...DEFAULTS, ...JSON.parse(localStorage.getItem("aeronav-settings") || "{}") };
    } catch {
      return DEFAULTS;
    }
  });
  const [open, setOpen] = useState(false);
  useEffect(() => {
    try { localStorage.setItem("aeronav-settings", JSON.stringify(settings)); } catch { /* stockage indisponible */ }
  }, [settings]);
  const update = (patch) => setSettings((s) => ({ ...s, ...patch }));
  const reset = () => setSettings(DEFAULTS);
  return <Ctx.Provider value={{ settings, update, reset, open, setOpen }}>{children}</Ctx.Provider>;
}

export const useSettings = () => useContext(Ctx);
