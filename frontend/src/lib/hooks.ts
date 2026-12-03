import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";

import { ApiError, api } from "./api";
import type { SessionSummary } from "./types";

// ------------------------------------------------------------------ storage
export function readStorage<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw == null ? fallback : (JSON.parse(raw) as T);
  } catch {
    return fallback;
  }
}

export function writeStorage(key: string, value: unknown): void {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* private mode / blocked storage: preferences just won't persist */
  }
}

/** Per-tab storage (cleared when the tab closes); failures are silent by design. */
export function readSession<T>(key: string, fallback: T): T {
  try {
    const raw = sessionStorage.getItem(key);
    return raw == null ? fallback : (JSON.parse(raw) as T);
  } catch {
    return fallback;
  }
}

export function writeSession(key: string, value: unknown): void {
  try {
    sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* storage full or blocked: the conversation just won't survive a reload */
  }
}

export function usePersistentState<T>(key: string, initial: T) {
  const [value, setValue] = useState<T>(() => readStorage(key, initial));
  useEffect(() => {
    writeStorage(key, value);
  }, [key, value]);
  return [value, setValue] as const;
}

// -------------------------------------------------------------------- route
export type Route = { page: "home" } | { page: "session"; id: string; tab: string | null; sub: string | null };

function parseHash(hash: string): Route {
  const m = hash.match(/^#\/s\/([0-9a-f]{32})(?:\/([a-z]+))?(?:\/([a-z]+))?/);
  return m ? { page: "session", id: m[1], tab: m[2] ?? null, sub: m[3] ?? null } : { page: "home" };
}

export function useHashRoute() {
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash));
  useEffect(() => {
    const onChange = () => setRoute(parseHash(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  const navigate = useCallback((path: string) => {
    window.location.hash = path;
  }, []);
  return [route, navigate] as const;
}

// --------------------------------------------------------- recent sessions
export interface RecentSession {
  id: string;
  filename: string;
  at: number;
}
const RECENT_KEY = "recent-sessions";

export function useRecentSessions() {
  const [items, setItems] = usePersistentState<RecentSession[]>(RECENT_KEY, []);
  const add = useCallback(
    (s: { id: string; filename: string }) =>
      setItems((prev) => [{ id: s.id, filename: s.filename, at: Date.now() }, ...prev.filter((p) => p.id !== s.id)].slice(0, 6)),
    [setItems],
  );
  const remove = useCallback((id: string) => setItems((prev) => prev.filter((p) => p.id !== id)), [setItems]);
  return { items, add, remove };
}

// ------------------------------------------------------ live session status
/**
 * Follows a session's analysis via Server-Sent Events.
 * Falls back to polling if the stream can't be opened (proxies, old browsers).
 */
export function useSessionStream(id: string) {
  const qc = useQueryClient();
  const [summary, setSummary] = useState<SessionSummary | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    let disposed = false;
    let timer: number | undefined;
    setSummary(null);
    setError(null);

    const finish = (s: SessionSummary) => {
      qc.setQueryData(["session", id], s);
      if (s.status === "ready") qc.invalidateQueries({ queryKey: ["analysis", id] });
    };

    const poll = async () => {
      try {
        const s = await api.session(id);
        if (disposed) return;
        setSummary(s);
        if (s.status === "ready" || s.status === "error") return finish(s);
      } catch (e) {
        if (!disposed) setError(e instanceof ApiError ? e : new ApiError(0, String(e)));
        return;
      }
      timer = window.setTimeout(poll, 1000);
    };

    const es = new EventSource(api.eventsUrl(id));
    const onEvent = (e: MessageEvent) => {
      const s = JSON.parse(e.data) as SessionSummary;
      setSummary(s);
      if (s.status === "ready" || s.status === "error") {
        es.close();
        finish(s);
      }
    };
    es.addEventListener("progress", onEvent as EventListener);
    es.addEventListener("done", onEvent as EventListener);
    es.addEventListener("failed", onEvent as EventListener);
    es.onerror = () => {
      es.close();
      if (!disposed) poll();
    };

    return () => {
      disposed = true;
      es.close();
      window.clearTimeout(timer);
    };
  }, [id, qc]);

  return { summary, error };
}
