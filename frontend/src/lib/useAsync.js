import { useCallback, useEffect, useState } from "react";

// Charge des données au montage (et quand deps change) ; run() permet de relancer à la demande.
export function useAsync(fn, deps = [], { immediate = true } = {}) {
  const [state, setState] = useState({ data: null, loading: immediate, error: null });
  const run = useCallback(async (...args) => {
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const data = await fn(...args);
      setState({ data, loading: false, error: null });
      return data;
    } catch (error) {
      setState((s) => ({ ...s, loading: false, error }));
      return null;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => {
    if (immediate) run();
  }, [run, immediate]);
  return { ...state, run, setData: (data) => setState((s) => ({ ...s, data })) };
}
