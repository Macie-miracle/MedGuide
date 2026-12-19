"use client";

import {
  canUseProfessionalMode,
  t as translate,
  type Lang,
  type MessageKey,
  type Meta,
  type Mode,
  type User,
} from "@mediguide/core";
import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, session, setApiLang } from "@/lib/api";
import { useSavedLang, useSavedMode } from "@/lib/prefs";

interface AppState {
  lang: Lang;
  setLang: (lang: Lang) => void;
  /** Effective mode: Public for signed-out and Public-role users, whatever they pick. */
  mode: Mode;
  setMode: (mode: Mode) => void;
  canPro: boolean;
  user: User | null;
  userLoading: boolean;
  meta: Meta | undefined;
  signIn: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<void>;
  signOut: () => Promise<void>;
  t: (key: MessageKey, vars?: Record<string, string | number>) => string;
}

const AppContext = createContext<AppState | null>(null);


function Inner({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();
  const [lang, saveLang] = useSavedLang();
  const [chosenMode, saveMode] = useSavedMode();
  setApiLang(lang);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const sessionQuery = useQuery({
    queryKey: ["session"],
    queryFn: async () => (await session.get())?.user ?? null,
    staleTime: 60_000,
  });
  const user = sessionQuery.data ?? null;

  const metaQuery = useQuery({ queryKey: ["meta"], queryFn: () => api.meta(), staleTime: Infinity });

  const canPro = canUseProfessionalMode(user);
  const mode: Mode = canPro ? (chosenMode ?? user?.default_mode ?? "professional") : "public";

  const setLang = useCallback(
    (next: Lang) => {
      setApiLang(next);
      saveLang(next);
      // Text comes back localised from the API, so refetch everything.
      void qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "session" });
    },
    [qc, saveLang],
  );

  const setMode = useCallback((next: Mode) => saveMode(next), [saveMode]);

  const afterAuthChange = useCallback(
    async (next: User | null) => {
      qc.setQueryData(["session"], next);
      saveMode(null);
      await qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "session" });
    },
    [qc, saveMode],
  );

  const value = useMemo<AppState>(
    () => ({
      lang,
      setLang,
      mode,
      setMode,
      canPro,
      user,
      userLoading: sessionQuery.isLoading,
      meta: metaQuery.data,
      signIn: async (email, password) => {
        const res = await session.login(email, password);
        await afterAuthChange(res?.user ?? null);
      },
      register: async (email, password, fullName) => {
        const res = await session.register(email, password, fullName, lang);
        await afterAuthChange(res?.user ?? null);
      },
      signOut: async () => {
        await session.logout();
        await afterAuthChange(null);
      },
      t: (key, vars) => translate(lang, key, vars),
    }),
    [lang, setLang, mode, setMode, canPro, user, sessionQuery.isLoading, metaQuery.data, afterAuthChange],
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function AppProviders({ children }: { children: React.ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false },
        },
      }),
  );
  return (
    <QueryClientProvider client={client}>
      <Inner>{children}</Inner>
    </QueryClientProvider>
  );
}

export function useApp(): AppState {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProviders");
  return ctx;
}
