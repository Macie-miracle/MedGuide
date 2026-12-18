"use client";

import { ApiError, createClient, type Lang, type User } from "@mediguide/core";

let currentLang: Lang = "en";

export function setApiLang(lang: Lang) {
  currentLang = lang;
}

/** Browser API client. Requests go through this app's /api/mg proxy, which adds the token. */
export const api = createClient({
  baseUrl: "/api/mg",
  lang: () => currentLang,
  headers: { "x-mediguide": "1" },
});

async function sessionCall(method: string, body?: unknown) {
  const res = await fetch("/api/session", {
    method,
    headers: { "content-type": "application/json", "x-mediguide": "1" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data);
  return data as { user: User | null } | null;
}

export const session = {
  get: () => sessionCall("GET"),
  login: (email: string, password: string) => sessionCall("POST", { action: "login", email, password }),
  register: (email: string, password: string, full_name: string, locale: Lang) =>
    sessionCall("POST", { action: "register", email, password, full_name, locale }),
  logout: () => sessionCall("DELETE"),
};
