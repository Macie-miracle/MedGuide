import { describe, expect, it, vi } from "vitest";
import {
  ApiError,
  EVENT_TYPE,
  buildQuery,
  canReview,
  canUseProfessionalMode,
  createClient,
  formatDate,
  isIsoDate,
  productName,
  label,
  messages,
  t,
  type TokenPair,
  type TokenStore,
  type User,
} from "../src";

function jsonResponse(status: number, body: unknown): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function memoryStore(initial: TokenPair | null): TokenStore & { value: TokenPair | null } {
  return {
    value: initial,
    async get() {
      return this.value;
    },
    async set(v) {
      this.value = v;
    },
  };
}

const user = (role: User["role"]): User => ({
  id: "u1",
  email: "a@b.c",
  full_name: null,
  role,
  professional_verified: false,
  locale: "en",
  default_mode: "public",
});

describe("i18n", () => {
  it("has a Khmer string for every English key", () => {
    const missing = Object.keys(messages.en).filter(
      (k) => !messages.km[k as keyof typeof messages.km],
    );
    expect(missing).toEqual([]);
  });

  it("fills placeholders and keeps unknown ones", () => {
    expect(t("en", "emergencyCall", { number: "119" })).toBe("Emergency? Call 119");
    expect(t("km", "emergencyCall", { number: "119" })).toContain("119");
    expect(t("en", "results")).toBe("{count} results");
  });

  it("labels enums and falls back to readable text", () => {
    expect(label(EVENT_TYPE, "recall", "en")).toBe("Recall");
    expect(label(EVENT_TYPE, "something_new", "en")).toBe("Something new");
    expect(label(EVENT_TYPE, null, "en")).toBe("");
  });
});

describe("format", () => {
  it("shows API dates without a time-zone shift", () => {
    expect(formatDate("2026-12-16", "en")).toBe("16 Dec 2026");
  });

  it("mirrors the backend role rules", () => {
    expect(canReview(user("admin"))).toBe(true);
    expect(canReview(user("pharmacist_reviewer"))).toBe(true);
    expect(canReview(user("professional"))).toBe(false);
    expect(canUseProfessionalMode(user("professional"))).toBe(true);
    expect(canUseProfessionalMode(user("public"))).toBe(false);
    expect(canUseProfessionalMode(null)).toBe(false);
  });
});

describe("client", () => {
  it("builds queries without empty values", () => {
    expect(buildQuery({ q: "met", atc: undefined, page: 1, x: "", y: null })).toBe("?q=met&page=1");
    expect(buildQuery({})).toBe("");
  });

  it("adds the UI language and the access token", async () => {
    const fetch = vi.fn(async () => jsonResponse(200, { items: [] }));
    const api = createClient({
      baseUrl: "https://api.test/api/v1/",
      fetch,
      lang: () => "km",
      tokens: memoryStore({ access_token: "A", refresh_token: "R" }),
    });
    await api.medicines({ q: "metformin" });
    const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("https://api.test/api/v1/medicines?q=metformin&lang=km");
    expect((init.headers as Record<string, string>).authorization).toBe("Bearer A");
  });

  it("refreshes an expired token once and retries", async () => {
    const store = memoryStore({ access_token: "old", refresh_token: "R" });
    const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        expect(JSON.parse(init!.body as string)).toEqual({ refresh_token: "R" });
        return jsonResponse(200, { access_token: "new", refresh_token: "R2" });
      }
      const auth = (init!.headers as Record<string, string>).authorization;
      return auth === "Bearer new" ? jsonResponse(200, { id: "u1" }) : jsonResponse(401, {});
    });
    const api = createClient({ baseUrl: "https://api.test", fetch, tokens: store });
    await expect(api.me()).resolves.toEqual({ id: "u1" });
    expect(store.value).toEqual({ access_token: "new", refresh_token: "R2" });
    expect(fetch).toHaveBeenCalledTimes(3);
  });

  it("clears tokens and reports when the refresh fails", async () => {
    const store = memoryStore({ access_token: "old", refresh_token: "R" });
    const onAuthLost = vi.fn();
    const fetch = vi.fn(async () => jsonResponse(401, { detail: "Not authenticated" }));
    const api = createClient({ baseUrl: "https://api.test", fetch, tokens: store, onAuthLost });
    const err = await api.me().catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(401);
    expect(err.message).toBe("Not authenticated");
    expect(store.value).toBeNull();
    expect(onAuthLost).toHaveBeenCalledOnce();
  });

  it("turns validation errors into a readable message", async () => {
    const fetch = vi.fn(async () =>
      jsonResponse(422, { detail: [{ loc: ["body", "email"], msg: "value is not a valid email" }] }),
    );
    const api = createClient({ baseUrl: "https://api.test", fetch });
    await expect(api.login("x", "y")).rejects.toThrow("email: value is not a valid email");
  });

  it("returns undefined for 204 responses", async () => {
    const fetch = vi.fn(async () => new Response(null, { status: 204 }));
    const api = createClient({ baseUrl: "https://api.test", fetch });
    await expect(api.unsubscribe("s1")).resolves.toBeUndefined();
    expect((fetch.mock.calls[0] as unknown as [string, RequestInit])[1].method).toBe("DELETE");
  });

  it("does not send lang to endpoints that ignore it", async () => {
    const fetch = vi.fn(async () => jsonResponse(200, []));
    const api = createClient({ baseUrl: "/api/mg", fetch, lang: () => "en" });
    await api.reviewTasks();
    expect((fetch.mock.calls[0] as unknown as [string])[0]).toBe("/api/mg/review/tasks?status=open");
  });
});

describe("stock client", () => {
  it("sends FEFO dispense and threshold writes with the right method and body", async () => {
    const calls: { url: string; method: string; body: unknown }[] = [];
    const fetchMock = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      calls.push({
        url: String(url),
        method: init?.method ?? "GET",
        body: init?.body ? JSON.parse(String(init.body)) : null,
      });
      return jsonResponse(200, { items: [] });
    });
    const api = createClient({ baseUrl: "/api/mg", fetch: fetchMock as typeof fetch, lang: () => "km" });
    await api.dispense("p1", "prod1", 3);
    await api.setThreshold("p1", "prod1", 10, 60);
    await api.stock("p1", "low_stock");
    expect(calls[0]).toEqual({
      url: "/api/mg/pharmacies/p1/dispense",
      method: "POST",
      body: { product_id: "prod1", quantity: 3 },
    });
    expect(calls[1]).toMatchObject({
      url: "/api/mg/pharmacies/p1/thresholds/prod1",
      method: "PUT",
      body: { min_quantity: 10, near_expiry_days: 60 },
    });
    expect(calls[2].url).toBe("/api/mg/pharmacies/p1/stock?flag=low_stock&lang=km");
  });
});

describe("stock formatting", () => {
  it("names a product and validates ISO dates", () => {
    expect(
      productName({ generic_name: "metformin", brand_name: null, strength: "500 mg", dosage_form: "film_coated_tablet" }),
    ).toBe("metformin 500 mg film coated tablet");
    expect(isIsoDate("2027-02-28")).toBe(true);
    expect(isIsoDate("2027-02-30")).toBe(false);
    expect(isIsoDate("28/02/2027")).toBe(false);
  });
});
