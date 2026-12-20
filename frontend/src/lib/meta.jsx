import { createContext, useContext, useEffect, useState } from "react";
import { api } from "./api";

// Métadonnées (avions, saisons, règles, scénarios, itinéraires) + état de la connexion Neo4j.
const Ctx = createContext({ meta: null, health: null, error: null, refresh: () => {} });

export function MetaProvider({ children }) {
  const [state, setState] = useState({ meta: null, health: null, error: null });
  const refresh = async () => {
    try {
      const [meta, health] = await Promise.all([api.meta(), api.health()]);
      setState({ meta, health, error: null });
    } catch (error) {
      setState((s) => ({ ...s, error }));
    }
  };
  useEffect(() => { refresh(); }, []);
  return <Ctx.Provider value={{ ...state, refresh }}>{children}</Ctx.Provider>;
}

export const useMeta = () => useContext(Ctx);
