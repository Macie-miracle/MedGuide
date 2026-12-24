import { describe, expect, it, vi } from "vitest";
import {
  ACCESS_COOKIE,
  REFRESH_COOKIE,
  csrfOk,
  forwardWithSession,
  proxyAllowed,
  relay,
  type CookieJar,
} from "@/lib/server/bff";

function jar(initial: Record<string, string>): CookieJar & { values: Record<string, string> } {
  const values = { ...initial };
  return {
    values,
    get: (name) => (name in values ? { value: values[name] } : undefined),
    set: (name, value) => {
      values[name] = value;
    },
    delete: (name) => {
      delete values[name];
    },
  };
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

describe("csrfOk", () => {
  const req = (method: string, headers: Record<string, string>) =>
    new Request("http://app.test/api/mg/x", { method, headers });

  it("allows safe methods without the header", () => {
    expect(csrfOk(req("GET", {}))).toBe(true);
  });

  it("requires the custom header on writes", () => {
    expect(csrfOk(req("POST", {}))).toBe(false);
    expect(csrfOk(req("POST", { "x-mediguide": "1", host: "app.test" }))).toBe(true);
  });

  it("rejects writes from another origin", () => {
    expect(
      csrfOk(req("POST", { "x-mediguide": "1", host: "app.test", origin: "https://evil.test" })),
    ).toBe(false);
    expect(
      csrfOk(req("DELETE", { "x-mediguide": "1", host: "app.test", origin: "http://app.test" })),
    ).toBe(true);
  });

  it("accepts this site behind a proxy, whichever header has the public host", () => {
    const proxied = (origin: string) =>
      csrfOk(
        req("POST", {
          "x-mediguide": "1",
          host: "localhost:3000",
          "x-forwarded-host": "demo-3000.app.github.dev",
          origin,
        }),
      );
    expect(proxied("https://demo-3000.app.github.dev")).toBe(true);
    expect(proxied("http://localhost:3000")).toBe(true);
    expect(proxied("https://evil.test")).toBe(false);
  });
});

describe("proxyAllowed", () => {
  it("keeps token endpoints and path tricks out", () => {
    expect(proxyAllowed(["medicines"])).toBe(true);
    expect(proxyAllowed(["auth", "login"])).toBe(false);
    expect(proxyAllowed(["..", "admin"])).toBe(false);
    expect(proxyAllowed([])).toBe(false);
  });
});

describe("forwardWithSession", () => {
  it("adds the access token from the cookie", async () => {
    const fetch = vi.fn(async () => json(200, { ok: true }));
    const cookies = jar({ [ACCESS_COOKIE]: "A" });
    const res = await forwardWithSession(cookies, { method: "GET", path: "/me" }, fetch);
    expect(res.status).toBe(200);
    const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://localhost:8000/api/v1/me");
    expect((init.headers as Record<string, string>).authorization).toBe("Bearer A");
  });

  it("refreshes once on 401 and stores the new tokens", async () => {
    const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).endsWith("/auth/refresh")) return json(200, { access_token: "A2", refresh_token: "R2" });
      const auth = (init?.headers as Record<string, string>).authorization;
      return auth === "Bearer A2" ? json(200, { id: 1 }) : json(401, {});
    });
    const cookies = jar({ [ACCESS_COOKIE]: "A", [REFRESH_COOKIE]: "R" });
    const res = await forwardWithSession(cookies, { method: "GET", path: "/me" }, fetch);
    expect(res.status).toBe(200);
    expect(cookies.values).toEqual({ [ACCESS_COOKIE]: "A2", [REFRESH_COOKIE]: "R2" });
  });

  it("clears the session when the refresh token is rejected", async () => {
    const fetch = vi.fn(async () => json(401, { detail: "expired" }));
    const cookies = jar({ [ACCESS_COOKIE]: "A", [REFRESH_COOKIE]: "R" });
    const res = await forwardWithSession(cookies, { method: "GET", path: "/me" }, fetch);
    expect(res.status).toBe(401);
    expect(cookies.values).toEqual({});
  });
});

describe("relay", () => {
  it("passes status and body but drops other headers", async () => {
    const upstream = new Response('{"a":1}', {
      status: 201,
      headers: { "content-type": "application/json", "set-cookie": "x=1", "retry-after": "5" },
    });
    const res = relay(upstream);
    expect(res.status).toBe(201);
    expect(res.headers.get("set-cookie")).toBeNull();
    expect(res.headers.get("retry-after")).toBe("5");
    expect(await res.json()).toEqual({ a: 1 });
  });

  it("handles 204", () => {
    expect(relay(new Response(null, { status: 204 })).status).toBe(204);
  });
});
