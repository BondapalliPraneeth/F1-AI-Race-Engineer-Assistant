import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type EventItem } from "./api";

interface Ctx {
  sessionId: number | null;
  setSessionId: (id: number) => void;
  events: EventItem[];
  loading: boolean;
  error: Error | null;
}
const SessionCtx = createContext<Ctx>({ sessionId: null, setSessionId: () => {}, events: [], loading: true, error: null });
const KEY = "apexmind.session";

function readStored(): number | null {
  try {
    const v = localStorage.getItem(KEY);
    return v ? Number(v) : null;
  } catch {
    return null;
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const { data, isLoading, error } = useQuery({ queryKey: ["events"], queryFn: () => api.events(), staleTime: 60_000 });
  const [sessionId, setId] = useState<number | null>(readStored);
  const events = data?.items ?? [];

  useEffect(() => {
    if (!events.length) return;
    const ids = events.flatMap((e) => e.sessions.map((s) => s.id));
    if (sessionId === null || !ids.includes(sessionId)) {
      // Default to the first stored race session.
      const first = events.find((e) => e.sessions.length)?.sessions[0]?.id ?? null;
      setId(first);
    }
  }, [events, sessionId]);

  const value = useMemo<Ctx>(
    () => ({
      sessionId,
      setSessionId: (id: number) => {
        setId(id);
        try {
          localStorage.setItem(KEY, String(id));
        } catch {
          /* storage unavailable */
        }
      },
      events,
      loading: isLoading,
      error: (error as Error) ?? null,
    }),
    [sessionId, events, isLoading, error],
  );
  return <SessionCtx.Provider value={value}>{children}</SessionCtx.Provider>;
}

export const useSession = () => useContext(SessionCtx);
