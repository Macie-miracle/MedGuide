"use client";

import { isLang, type Lang, type Mode } from "@mediguide/core";
import { useSyncExternalStore } from "react";

// Language and mode choices kept in localStorage. The server render always uses the
// defaults; the browser switches to the saved values after hydration.

const LANG_KEY = "mediguide.lang";
const MODE_KEY = "mediguide.mode";
const listeners = new Set<() => void>();

function subscribe(fn: () => void) {
  listeners.add(fn);
  const onStorage = (e: StorageEvent) => {
    if (e.key === LANG_KEY || e.key === MODE_KEY) fn();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(fn);
    window.removeEventListener("storage", onStorage);
  };
}

function read(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string | null) {
  try {
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, value);
  } catch {
    // Private browsing: keep working without persistence.
  }
  listeners.forEach((fn) => fn());
}

export function useSavedLang(): [Lang, (l: Lang) => void] {
  const raw = useSyncExternalStore(subscribe, () => read(LANG_KEY), () => null);
  return [isLang(raw) ? raw : "en", (l) => write(LANG_KEY, l)];
}

export function useSavedMode(): [Mode | null, (m: Mode | null) => void] {
  const raw = useSyncExternalStore(subscribe, () => read(MODE_KEY), () => null);
  const mode = raw === "professional" || raw === "public" ? raw : null;
  return [mode, (m) => write(MODE_KEY, m)];
}
