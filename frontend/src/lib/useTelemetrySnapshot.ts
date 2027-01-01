import { useCallback, useEffect, useState } from "react";
import { useOperatorAuth } from "@/components/layout/OperatorAuthContext";
import { readSnapshot, TelemetryApiError, type TelemetrySnapshot } from "./telemetryApi";

export function useTelemetrySnapshot(windowSize: number, autoRefresh = false) {
  const { token, clearToken } = useOperatorAuth();
  const [requestedId, setRequestedId] = useState("");
  const [snapshot, setSnapshot] = useState<TelemetrySnapshot>();
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [refreshTick, setRefreshTick] = useState(0);
  const refresh = useCallback(() => setRefreshTick(n => n + 1), []);

  useEffect(() => {
    if (!token) return;
    let active = true;
    async function sync() {
      setLoading(true);
      try {
        const result = await readSnapshot(token, requestedId, windowSize);
        if (!active) return;
        setSnapshot(result);
        setError(null);
      } catch (err) {
        if (!active) return;
        if (err instanceof TelemetryApiError && err.status === 401) {
          clearToken("Authentication failed (401). Check the local key and try again.");
        } else {
          setError(err instanceof Error ? err.message : "Telemetry unavailable");
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void sync();
    return () => { active = false; };
  }, [token, requestedId, refreshTick, clearToken, windowSize]);

  const interval = snapshot?.device?.interval_ms ?? 0;
  useEffect(() => {
    if (!autoRefresh || !token || loading) return;
    const id = setTimeout(refresh, Math.max(interval, error ? 10000 : 2000));
    return () => clearTimeout(id);
  }, [autoRefresh, token, loading, interval, error, refresh]);

  function selectDevice(id: string) {
    setSnapshot(undefined);
    setError(null);
    setRequestedId(id);
  }

  return { snapshot, error, loading, refresh, refreshTick, selectDevice, stale: !!snapshot && !!error };
}
