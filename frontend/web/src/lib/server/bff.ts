// Backend-for-frontend helpers. The browser never sees API tokens: they live in httpOnly
// cookies and this server adds them when it forwards a request to the FastAPI backend.
import "server-only";

export const ACCESS_COOKIE = "mg_at";
export const REFRESH_COOKIE = "mg_rt";
export const CSRF_HEADER = "x-mediguide";

const ACCESS_MAX_AGE = 15 * 60;
const REFRESH_MAX_AGE = 30 * 24 * 60 * 60;

export interface Tokens {
  access_token: string;
  refresh_token: string;
}

export interface CookieJar {
  get(name: string): { value: string } | undefined;
  set(name: string, value: string, options: Record<string, unknown>): void;
  delete(name: string): void;
}

export function apiBase(): string {
  const root = (process.env.MEDIGUIDE_API_URL ?? "http://localhost:8000").replace(/\/$/, "");
  return `${root}/api/v1`;
}

function cookieOptions(maxAge: number) {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge,
  };
}

export function storeTokens(jar: CookieJar, tokens: Tokens): void {
  jar.set(ACCESS_COOKIE, tokens.access_token, cookieOptions(ACCESS_MAX_AGE));
  jar.set(REFRESH_COOKIE, tokens.refresh_token, cookieOptions(REFRESH_MAX_AGE));
}

export function clearTokens(jar: CookieJar): void {
  jar.delete(ACCESS_COOKIE);
  jar.delete(REFRESH_COOKIE);
}

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

/**
 * Cookies are sent with cross-site requests, so every state-changing call must carry our
 * custom header (a cross-site form cannot set one) and, when the browser sends Origin, come
 * from this site. Reverse proxies differ in which header carries the public host (GitHub
 * Codespaces also rewrites Origin to match Host), so Origin may match either one. A cross-site
 * page can set neither.
 */
export function csrfOk(req: Request): boolean {
  if (SAFE_METHODS.has(req.method)) return true;
  if (req.headers.get(CSRF_HEADER) !== "1") return false;
  const origin = req.headers.get("origin");
  if (!origin) return true;
  const hosts = [req.headers.get("x-forwarded-host"), req.headers.get("host")];
  try {
    return hosts.includes(new URL(origin).host);
  } catch {
    return false;
  }
}

/** Paths the browser may reach through the proxy. Token endpoints stay server-side. */
export function proxyAllowed(path: string[]): boolean {
  if (path.length === 0) return false;
  if (path.some((p) => p === ".." || p === "." || p.includes("/") || p.includes("\\"))) return false;
  return path[0] !== "auth";
}

export interface ForwardInput {
  method: string;
  path: string;
  search?: string;
  body?: string;
  accessToken?: string;
  acceptLanguage?: string | null;
}

export async function forward(input: ForwardInput, fetchImpl: typeof fetch = fetch) {
  const headers: Record<string, string> = { accept: "application/json" };
  if (input.body !== undefined) headers["content-type"] = "application/json";
  if (input.accessToken) headers.authorization = `Bearer ${input.accessToken}`;
  if (input.acceptLanguage) headers["accept-language"] = input.acceptLanguage;
  return fetchImpl(`${apiBase()}${input.path}${input.search ?? ""}`, {
    method: input.method,
    headers,
    body: input.body,
    cache: "no-store",
  });
}

export async function refreshTokens(
  refreshToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<Tokens | null> {
  const res = await fetchImpl(`${apiBase()}/auth/refresh`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
    cache: "no-store",
  });
  if (!res.ok) return null;
  return (await res.json()) as Tokens;
}

/**
 * Forward with the caller's access token; on 401 refresh once and retry. Updates the cookie
 * jar when tokens change and clears it when the session cannot be renewed.
 */
export async function forwardWithSession(
  jar: CookieJar,
  input: Omit<ForwardInput, "accessToken">,
  fetchImpl: typeof fetch = fetch,
): Promise<Response> {
  const access = jar.get(ACCESS_COOKIE)?.value;
  const refresh = jar.get(REFRESH_COOKIE)?.value;
  let res = await forward({ ...input, accessToken: access }, fetchImpl);
  if (res.status === 401 && refresh) {
    const tokens = await refreshTokens(refresh, fetchImpl);
    if (tokens) {
      storeTokens(jar, tokens);
      res = await forward({ ...input, accessToken: tokens.access_token }, fetchImpl);
    } else {
      clearTokens(jar);
    }
  }
  return res;
}

/** Copy the backend response, keeping only safe headers. */
export function relay(res: Response): Response {
  const headers = new Headers({ "cache-control": "no-store" });
  const type = res.headers.get("content-type");
  if (type) headers.set("content-type", type);
  const retry = res.headers.get("retry-after");
  if (retry) headers.set("retry-after", retry);
  const noBody = res.status === 204 || res.status === 304;
  return new Response(noBody ? null : res.body, { status: res.status, headers });
}
