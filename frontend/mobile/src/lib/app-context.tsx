import {
  canUseProfessionalMode,
  isLang,
  t as translate,
  type Lang,
  type MessageKey,
  type Meta,
  type Mode,
  type User,
} from "@mediguide/core";
import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import * as SecureStore from "expo-secure-store";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, onAuthLost, secureTokens, setApiLang } from "./api";

interface AppState {
  ready: boolean;
  lang: Lang;
  setLang: (lang: Lang) => void;
  /** Effective mode: Public for signed-out and Public-role users, whatever they pick. */
  mode: Mode;
  setMode: (mode: Mode) => void;
  canPro: boolean;
  user: User | null;
  meta: Meta | undefined;
  signIn: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<void>;
  signOut: () => Promise<void>;
  t: (key: MessageKey, vars?: Record<string, string | number>) => string;
}

const AppContext = createContext<AppState | null>(null);
const PREFS_KEY = "mediguide.prefs";

function Inner({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();
  const [ready, setReady] = useState(false);
  const [lang, setLangState] = useState<Lang>("en");
  const [chosenMode, setChosenMode] = useState<Mode | null>(null);

  useEffect(() => {
    let alive = true;
    SecureStore.getItemAsync(PREFS_KEY)
      .then((raw) => {
        if (!alive || !raw) return;
        const p = JSON.parse(raw) as { lang?: string; mode?: string };
        if (isLang(p.lang)) {
          setApiLang(p.lang);
          setLangState(p.lang);
        }
        if (p.mode === "professional" || p.mode === "public") setChosenMode(p.mode);
      })
      .catch(() => {})
      .finally(() => alive && setReady(true));
    onAuthLost(() => qc.setQueryData(["session"], null));
    return () => {
      alive = false;
    };
  }, [qc]);

  const persist = useCallback((next: { lang: Lang; mode: Mode | null }) => {
    void SecureStore.setItemAsync(PREFS_KEY, JSON.stringify(next)).catch(() => {});
  }, []);

  const session = useQuery({
    queryKey: ["session"],
    queryFn: async () => ((await secureTokens.get()) ? await api.me().catch(() => null) : null),
    staleTime: 60_000,
  });
  const user = session.data ?? null;
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => api.meta(), staleTime: Infinity });

  const canPro = canUseProfessionalMode(user);
  const mode: Mode = canPro ? (chosenMode ?? user?.default_mode ?? "professional") : "public";

  const afterAuthChange = useCallback(async () => {
    setChosenMode(null);
    persist({ lang, mode: null });
    await qc.invalidateQueries();
  }, [qc, lang, persist]);

  const value = useMemo<AppState>(
    () => ({
      ready: ready && !session.isLoading,
      lang,
      setLang: (next) => {
        setApiLang(next);
        setLangState(next);
        persist({ lang: next, mode: chosenMode });
        void qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "session" });
      },
      mode,
      setMode: (next) => {
        setChosenMode(next);
        persist({ lang, mode: next });
      },
      canPro,
      user,
      meta: meta.data,
      signIn: async (email, password) => {
        await secureTokens.set(await api.login(email, password));
        await afterAuthChange();
      },
      register: async (email, password, fullName) => {
        await secureTokens.set(await api.register(email, password, fullName, lang));
        await afterAuthChange();
      },
      signOut: async () => {
        await secureTokens.set(null);
        qc.setQueryData(["session"], null);
        await afterAuthChange();
      },
      t: (key, vars) => translate(lang, key, vars),
    }),
    [ready, session.isLoading, lang, persist, chosenMode, qc, mode, canPro, user, meta.data, afterAuthChange],
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function AppProviders({ children }: { children: React.ReactNode }) {
  const [client] = useState(
    () => new QueryClient({ defaultOptions: { queries: { staleTime: 30_000, retry: 1 } } }),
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
