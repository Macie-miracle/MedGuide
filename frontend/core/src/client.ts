import type {
  ActiveAlerts,
  AssistantAnswer,
  AtcGroup,
  AtcMedicines,
  AtcNode,
  ChatSession,
  ChatSessionSummary,
  ChatTurn,
  ConsentKind,
  Consents,
  Digest,
  Disease,
  DiseaseSummary,
  InteractionCheck,
  Lang,
  LegalStatus,
  MedicineDetail,
  MedicineSummary,
  MedicineVersion,
  Meta,
  Mode,
  NewsEdit,
  NewsItem,
  NotificationFeed,
  Page,
  PatientGuide,
  PatientType,
  PipelineRun,
  ReferenceTopic,
  ReviewStatus,
  ReviewTask,
  ReviewTaskDetail,
  RunKind,
  Science,
  Source,
  SourceInput,
  SourcePatch,
  SourceTestResult,
  Subscription,
  SubscriptionInput,
  TechnologyType,
  TokenPair,
  TreatmentCategory,
  TreatmentMethod,
  TrendReport,
  User,
  Role,
  Channel,
  DispenseResult,
  Pharmacy,
  PharmacyDetail,
  PharmacyRole,
  ProductLabel,
  ReceiveInput,
  StockBatchInfo,
  StockFlag,
  StockMovementInfo,
  StockReport,
  WriteOffResult,
} from "./types";

/** Where the mobile app keeps its tokens (SecureStore). The web app keeps them server-side. */
export interface TokenStore {
  get(): Promise<TokenPair | null>;
  set(tokens: TokenPair | null): Promise<void>;
}

export interface ClientOptions {
  /** e.g. "https://api.mediguide.example/api/v1", or "/api/mg" behind the web app's proxy. */
  baseUrl: string;
  tokens?: TokenStore;
  fetch?: typeof fetch;
  /** Current UI language, sent as ?lang= so text comes back localised. */
  lang?: () => Lang;
  /** Called when the session has expired and the refresh token no longer works. */
  onAuthLost?: () => void;
  /** Sent with every request (the web app adds its CSRF header here). */
  headers?: Record<string, string>;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public body: unknown,
  ) {
    super(ApiError.describe(status, body));
    this.name = "ApiError";
  }

  static describe(status: number, body: unknown): string {
    const detail = (body as { detail?: unknown } | null)?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: string; loc?: unknown[] };
      if (first?.msg) {
        const field = Array.isArray(first.loc) ? first.loc[first.loc.length - 1] : undefined;
        return field ? `${String(field)}: ${first.msg}` : first.msg;
      }
    }
    return `Request failed (${status})`;
  }
}

export interface ReviewDecision {
  status: ReviewStatus;
  item_status?: string;
  version_no?: number | null;
}

type Query = Record<string, string | number | boolean | null | undefined>;

interface RequestOptions {
  query?: Query;
  body?: unknown;
  /** Do not add ?lang= (endpoints that ignore it). */
  noLang?: boolean;
}

export function buildQuery(query: Query | undefined): string {
  if (!query) return "";
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v === undefined || v === null || v === "") continue;
    params.set(k, String(v));
  }
  const s = params.toString();
  return s ? `?${s}` : "";
}

export function createClient(opts: ClientOptions) {
  const doFetch = opts.fetch ?? ((input: RequestInfo | URL, init?: RequestInit) => fetch(input, init));
  const base = opts.baseUrl.replace(/\/$/, "");
  let refreshing: Promise<boolean> | null = null;

  async function refresh(): Promise<boolean> {
    if (!opts.tokens) return false;
    const current = await opts.tokens.get();
    if (!current?.refresh_token) return false;
    const res = await doFetch(`${base}/auth/refresh`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ refresh_token: current.refresh_token }),
    });
    if (!res.ok) {
      await opts.tokens.set(null);
      opts.onAuthLost?.();
      return false;
    }
    await opts.tokens.set((await res.json()) as TokenPair);
    return true;
  }

  async function request<T>(method: string, path: string, ro: RequestOptions = {}): Promise<T> {
    const query: Query = { ...ro.query };
    if (!ro.noLang && opts.lang && query.lang === undefined) query.lang = opts.lang();
    const url = `${base}${path}${buildQuery(query)}`;

    const send = async (): Promise<Response> => {
      const headers: Record<string, string> = { accept: "application/json", ...opts.headers };
      if (ro.body !== undefined) headers["content-type"] = "application/json";
      const tokens = opts.tokens ? await opts.tokens.get() : null;
      if (tokens?.access_token) headers.authorization = `Bearer ${tokens.access_token}`;
      return doFetch(url, {
        method,
        headers,
        body: ro.body === undefined ? undefined : JSON.stringify(ro.body),
      });
    };

    let res = await send();
    if (res.status === 401 && opts.tokens) {
      refreshing ??= refresh().finally(() => {
        refreshing = null;
      });
      if (await refreshing) res = await send();
    }
    if (res.status === 204) return undefined as T;
    const text = await res.text();
    let body: unknown = null;
    if (text) {
      try {
        body = JSON.parse(text);
      } catch {
        body = { detail: text };
      }
    }
    if (!res.ok) throw new ApiError(res.status, body);
    return body as T;
  }

  const get = <T>(path: string, query?: Query, noLang = false) =>
    request<T>("GET", path, { query, noLang });
  const post = <T>(path: string, body?: unknown, query?: Query) =>
    request<T>("POST", path, { body: body ?? {}, query, noLang: true });
  const patch = <T>(path: string, body: unknown) =>
    request<T>("PATCH", path, { body, noLang: true });
  const put = <T>(path: string, body: unknown) =>
    request<T>("PUT", path, { body, noLang: true });
  const del = <T>(path: string, query?: Query) =>
    request<T>("DELETE", path, { query, noLang: true });

  return {
    request,

    // Session
    meta: () => get<Meta>("/meta", undefined, true),
    login: (email: string, password: string) =>
      post<TokenPair>("/auth/login", { email, password }),
    register: (email: string, password: string, fullName?: string, locale: Lang = "en") =>
      post<TokenPair>("/auth/register", { email, password, full_name: fullName || null, locale }),
    me: () => get<User>("/me", undefined, true),
    updateMe: (body: { full_name?: string | null; locale?: Lang; default_mode?: Mode }) =>
      patch<User>("/me", body),

    // Catalogue
    medicines: (q: {
      q?: string;
      atc?: string;
      class?: string;
      form?: string;
      route?: string;
      legal_status?: LegalStatus;
      technology_type?: TechnologyType;
      disease?: string;
      letter?: string;
      page?: number;
      size?: number;
    }) => get<Page<MedicineSummary>>("/medicines", q),
    medicine: (id: string, mode?: Mode) => get<MedicineDetail>(`/medicines/${id}`, { mode }),
    medicineVersions: (id: string) =>
      get<MedicineVersion[]>(`/medicines/${id}/versions`, undefined, true),
    checkInteractions: (ids: string[]) =>
      request<InteractionCheck>("POST", "/interactions/check", { body: { medicine_ids: ids } }),
    atcGroups: () => get<AtcGroup[]>("/atc"),
    atcNode: (code: string) => get<AtcNode>(`/atc/${encodeURIComponent(code)}`),
    atcMedicines: (code: string, page = 1, size = 50) =>
      get<AtcMedicines>(`/atc/${encodeURIComponent(code)}/medicines`, { page, size }),
    diseases: (q?: string) => get<DiseaseSummary[]>("/diseases", { q }),
    disease: (id: string) => get<Disease>(`/diseases/${id}`),
    treatmentMethods: (category?: TreatmentCategory) =>
      get<TreatmentMethod[]>("/treatment-methods", { category }),
    patientGuides: (type?: PatientType) => get<PatientGuide[]>("/patient-guides", { type }),
    referenceTopics: (science?: Science) => get<ReferenceTopic[]>("/reference-topics", { science }),

    // Daily digest and trends
    digest: (mode?: Mode, date?: string) => get<Digest>("/digest", { mode, date }),
    digestItem: (id: string, mode?: Mode) => get<NewsItem>(`/digest/items/${id}`, { mode }),
    activeAlerts: (mode?: Mode, days?: number) => get<ActiveAlerts>("/alerts/active", { mode, days }),
    /** The latest trend report, or null before the first one exists. */
    trends: (period: "week" | "month" = "week", mode?: Mode) =>
      get<TrendReport>("/trends/latest", { period, mode }).catch((e: unknown) => {
        if (e instanceof ApiError && e.status === 404) return null;
        throw e;
      }),

    // Me: alerts, devices, consent
    subscriptions: () => get<Subscription[]>("/me/subscriptions", undefined, true),
    subscribe: (body: SubscriptionInput) => post<Subscription>("/me/subscriptions", body),
    updateSubscription: (id: string, body: { channels?: Channel[]; urgent_only?: boolean }) =>
      patch<Subscription>(`/me/subscriptions/${id}`, body),
    unsubscribe: (id: string) => del<void>(`/me/subscriptions/${id}`),
    registerDevice: (token: string, platform: "ios" | "android" | "web") =>
      post<{ id: string }>("/me/devices", { token, platform }),
    unregisterDevice: (token: string) => del<void>("/me/devices", { token }),
    notifications: (unread = false, limit = 50) =>
      get<NotificationFeed>("/me/notifications", { unread: unread || undefined, limit }),
    markRead: (id: string) => post<{ id: string; read: boolean }>(`/me/notifications/${id}/read`),
    consents: () => get<Consents>("/me/consents", undefined, true),
    grantConsent: (kind: ConsentKind) => post<Partial<Consents>>(`/me/consents/${kind}`),
    revokeConsent: (kind: ConsentKind) => del<Partial<Consents>>(`/me/consents/${kind}`),

    // Assistant
    ask: (body: {
      question: string;
      mode?: Mode;
      lang?: Lang;
      session_id?: string | null;
      history?: ChatTurn[];
    }) => post<AssistantAnswer>("/assistant/ask", body),
    chatSessions: () => get<ChatSessionSummary[]>("/assistant/sessions", undefined, true),
    chatSession: (id: string) => get<ChatSession>(`/assistant/sessions/${id}`, undefined, true),
    deleteChatSession: (id: string) => del<void>(`/assistant/sessions/${id}`),

    // Pharmacy stock
    products: (q: string, limit = 20) =>
      get<{ items: ProductLabel[] }>("/products", { q, limit }, true).then((r) => r.items),
    pharmacies: () => get<{ items: Pharmacy[] }>("/pharmacies", undefined, true).then((r) => r.items),
    createPharmacy: (body: { name: string; licence_no?: string | null; address?: string | null }) =>
      post<Pharmacy>("/pharmacies", body),
    pharmacy: (id: string) => get<PharmacyDetail>(`/pharmacies/${id}`, undefined, true),
    updatePharmacy: (
      id: string,
      body: { name?: string; licence_no?: string | null; address?: string | null },
    ) => patch<Pharmacy>(`/pharmacies/${id}`, body),
    addMember: (id: string, email: string, role: PharmacyRole = "staff") =>
      post<{ user_id: string; email: string; role: PharmacyRole }>(`/pharmacies/${id}/members`, {
        email,
        role,
      }),
    removeMember: (id: string, userId: string) => del<void>(`/pharmacies/${id}/members/${userId}`),
    stock: (id: string, flag?: StockFlag) => get<StockReport>(`/pharmacies/${id}/stock`, { flag }),
    receive: (id: string, body: ReceiveInput) => post<StockBatchInfo>(`/pharmacies/${id}/receive`, body),
    dispense: (id: string, productId: string, quantity: number) =>
      post<DispenseResult>(`/pharmacies/${id}/dispense`, { product_id: productId, quantity }),
    adjustBatch: (
      id: string,
      batchId: string,
      qtyDelta: number,
      reason: "adjust" | "expire" | "recall_return" = "adjust",
    ) => post<StockBatchInfo>(`/pharmacies/${id}/batches/${batchId}/adjust`, { qty_delta: qtyDelta, reason }),
    writeOffExpired: (id: string) => post<WriteOffResult>(`/pharmacies/${id}/write-off-expired`),
    movements: (id: string, productId?: string, limit = 50) =>
      get<{ items: StockMovementInfo[] }>(
        `/pharmacies/${id}/movements`,
        { product_id: productId, limit },
        true,
      ).then((r) => r.items),
    setThreshold: (id: string, productId: string, minQuantity: number, nearExpiryDays = 90) =>
      put<{ product_id: string; min_quantity: number; near_expiry_days: number }>(
        `/pharmacies/${id}/thresholds/${productId}`,
        { min_quantity: minQuantity, near_expiry_days: nearExpiryDays },
      ),

    // Admin and reviewers
    reviewTasks: (status: ReviewStatus = "open", entityType?: string) =>
      get<ReviewTask[]>("/review/tasks", { status, entity_type: entityType }, true),
    reviewTask: (id: string) => get<ReviewTaskDetail>(`/review/tasks/${id}`, undefined, true),
    approveTask: (id: string, note?: string, edits?: NewsEdit) =>
      post<ReviewDecision>(`/review/tasks/${id}/approve`, { note: note || null, edits: edits ?? null }),
    rejectTask: (id: string, note?: string) =>
      post<ReviewDecision>(`/review/tasks/${id}/reject`, { note: note || null }),
    sources: () => get<Source[]>("/sources", undefined, true),
    createSource: (body: SourceInput) => post<Source>("/sources", body),
    updateSource: (id: string, body: SourcePatch) => patch<Source>(`/sources/${id}`, body),
    testSource: (id: string) => post<SourceTestResult>(`/sources/${id}/test`),
    pipelineRuns: (kind?: RunKind, limit = 20) =>
      get<PipelineRun[]>("/pipeline/runs", { kind, limit }, true),
    startRun: (kind: RunKind) => post<PipelineRun>("/pipeline/runs", { kind }),
    users: () => get<User[]>("/users", undefined, true),
    setRole: (id: string, role: Role) => patch<User>(`/users/${id}/role`, { role }),
  };
}

export type MediGuideClient = ReturnType<typeof createClient>;
