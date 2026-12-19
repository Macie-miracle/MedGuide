"use client";

import {
  CONFIDENCE,
  REVIEW_REASON,
  canReview,
  formatDateTime,
  hostOf,
  isAdmin,
  label,
  type Lang,
  type NewsEdit,
  type ReviewStatus,
  type ReviewTaskDetail,
  type RunKind,
  type Source,
  type SourceInput,
  type SourceKind,
  type SourceTestResult,
  type SourceTrust,
  type FetchMethod,
} from "@mediguide/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { useApp } from "@/components/app-context";
import { RequireUser } from "@/components/shell";
import { Async, Empty, ErrorBox, Segmented } from "@/components/ui";
import { api } from "@/lib/api";

// ---------------------------------------------------------------- Review queue

export function ReviewListView() {
  return (
    <RequireUser allow={canReview}>
      <ReviewList />
    </RequireUser>
  );
}

function ReviewList() {
  const { t, lang } = useApp();
  const [status, setStatus] = useState<ReviewStatus>("open");
  const tasks = useQuery({ queryKey: ["review", status], queryFn: () => api.reviewTasks(status) });
  return (
    <div className="stack">
      <div className="page-head">
        <h1>{t("reviewQueue")}</h1>
        <Segmented
          ariaLabel={t("status")}
          value={status}
          onChange={setStatus}
          options={[
            { value: "open", label: t("open") },
            { value: "approved", label: t("approved") },
            { value: "edited", label: t("edited") },
            { value: "rejected", label: t("rejected") },
          ]}
        />
      </div>
      <Async query={tasks}>
        {(rows) =>
          rows.length === 0 ? (
            <Empty />
          ) : (
            <table className="data">
              <thead>
                <tr>
                  <th>{t("headline")}</th>
                  <th>{t("reasons")}</th>
                  <th>{t("proposedBy")}</th>
                  <th>{t("started")}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <Link href={`/admin/review/${r.id}`}>{r.title}</Link>
                      <div className="muted small">
                        {r.entity_type.replace(/_/g, " ")} · {r.action.replace(/_/g, " ")}
                      </div>
                    </td>
                    <td>
                      <div className="row">
                        {r.reasons.map((x) => (
                          <span key={x} className={`badge ${x === "sponsored" ? "sponsored" : "claim"}`}>
                            {label(REVIEW_REASON, x, lang)}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="small">{r.proposed_by}</td>
                    <td className="small">{formatDateTime(r.created_at, lang)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        }
      </Async>
    </div>
  );
}

export function ReviewTaskView() {
  return (
    <RequireUser allow={canReview}>
      <ReviewTask />
    </RequireUser>
  );
}

function i18nText(value: unknown, lang: Lang): string {
  if (value && typeof value === "object") {
    const v = value as Record<string, string>;
    return v[lang] ?? v.en ?? "";
  }
  return value == null ? "" : String(value);
}

function ReviewTask() {
  const { id } = useParams<{ id: string }>();
  const { t, lang } = useApp();
  const task = useQuery({ queryKey: ["review-task", id], queryFn: () => api.reviewTask(id) });
  return <Async query={task}>{(d) => <ReviewTaskBody task={d} lang={lang} t={t} />}</Async>;
}

function ReviewTaskBody({
  task,
  lang,
  t,
}: {
  task: ReviewTaskDetail;
  lang: Lang;
  t: ReturnType<typeof useApp>["t"];
}) {
  const qc = useQueryClient();
  const router = useRouter();
  const [note, setNote] = useState("");
  const [editing, setEditing] = useState(false);
  const cur = task.current ?? {};
  const isNews = task.entity_type === "news_item";
  const [headline, setHeadline] = useState(i18nText(cur.headline, "en"));
  const [pro, setPro] = useState(i18nText(cur.summary_pro, "en"));
  const [plain, setPlain] = useState(i18nText(cur.summary_plain, "en"));

  const done = () => {
    void qc.invalidateQueries({ queryKey: ["review"] });
    void qc.invalidateQueries({ queryKey: ["review-task", task.id] });
    router.push("/admin/review");
  };
  const approve = useMutation({
    mutationFn: () => {
      const edits: NewsEdit | undefined =
        isNews && editing
          ? { headline: { en: headline }, summary_pro: { en: pro }, summary_plain: { en: plain } }
          : undefined;
      return api.approveTask(task.id, note, edits);
    },
    onSuccess: done,
  });
  const reject = useMutation({ mutationFn: () => api.rejectTask(task.id, note), onSuccess: done });

  const open = task.status === "open";
  return (
    <div className="stack">
      <div className="crumbs">
        <Link href="/admin/review">{t("reviewQueue")}</Link>
      </div>
      <h1>{task.title}</h1>
      <div className="row">
        {task.reasons.map((x) => (
          <span key={x} className={`badge ${x === "sponsored" ? "sponsored" : "claim"}`}>
            {label(REVIEW_REASON, x, lang)}
          </span>
        ))}
        <span className="muted small">
          {t("proposedBy")}: {task.proposed_by} · {formatDateTime(task.created_at, lang)}
        </span>
      </div>
      {task.verifier_notes ? (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>{t("verifierNotes")}</h2>
          <p style={{ margin: 0, whiteSpace: "pre-wrap" }}>{task.verifier_notes}</p>
        </div>
      ) : null}
      {task.note ? <div className="card">{task.note}</div> : null}

      {isNews ? (
        <div className="card stack">
          <div className="row">
            {cur.is_sponsored ? <span className="badge sponsored">{t("sponsored")}</span> : null}
            {cur.claim_type ? (
              <span className={`badge ${cur.claim_type === "regulatory_fact" ? "fact" : "claim"}`}>
                {cur.claim_type === "regulatory_fact" ? t("regulatoryFact") : t("marketingClaim")}
              </span>
            ) : null}
            {cur.confidence ? (
              <span className="badge">
                {t("confidence")}: {label(CONFIDENCE, String(cur.confidence), lang)}
              </span>
            ) : null}
            {cur.is_urgent ? <span className="badge urgent">{t("urgentEvents")}</span> : null}
          </div>
          <Detail term={t("headline")}>{i18nText(cur.headline, lang)}</Detail>
          <Detail term={t("summaryPro")}>{i18nText(cur.summary_pro, lang)}</Detail>
          <Detail term={t("summaryPlain")}>{i18nText(cur.summary_plain, lang)}</Detail>
          <Detail term={t("sources")}>
            {[cur.source_url, cur.second_source_url].filter(Boolean).map((u) => (
              <div key={String(u)}>
                <a href={String(u)} target="_blank" rel="noopener noreferrer">
                  {hostOf(String(u))}
                </a>
              </div>
            ))}
          </Detail>
          <p className="muted small" style={{ margin: 0 }}>
            {String(cur.drug_name ?? "")} {cur.atc_code ? `· ATC ${String(cur.atc_code)}` : ""}{" "}
            {cur.event_date ? `· ${String(cur.event_date)}` : ""}
          </p>
        </div>
      ) : null}

      {task.diff ? (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>{t("changes")}</h2>
          <table className="data">
            <thead>
              <tr>
                <th />
                <th>{t("before")}</th>
                <th>{t("after")}</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(task.diff).map(([field, d]) => (
                <tr key={field}>
                  <th scope="row">{field}</th>
                  <td className="diff">{JSON.stringify(d.before, null, 1)}</td>
                  <td className="diff">{JSON.stringify(d.after, null, 1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted small">{t("fourEyes")}</p>
        </div>
      ) : null}

      {open ? (
        <div className="card stack">
          {isNews ? (
            <label className="check">
              <input type="checkbox" checked={editing} onChange={(e) => setEditing(e.target.checked)} />
              {t("editBeforeApprove")}
            </label>
          ) : null}
          {editing ? (
            <>
              <label className="field">
                {t("headline")} (English)
                <input value={headline} onChange={(e) => setHeadline(e.target.value)} />
              </label>
              <label className="field">
                {t("summaryPro")} (English)
                <textarea value={pro} onChange={(e) => setPro(e.target.value)} />
              </label>
              <label className="field">
                {t("summaryPlain")} (English)
                <textarea value={plain} onChange={(e) => setPlain(e.target.value)} />
              </label>
            </>
          ) : null}
          <label className="field">
            {t("note")}
            <textarea value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} />
          </label>
          <div className="row">
            <button
              className="btn primary"
              disabled={approve.isPending || reject.isPending}
              onClick={() => approve.mutate()}
            >
              {t("approve")}
            </button>
            <button
              className="btn danger"
              disabled={approve.isPending || reject.isPending}
              onClick={() => reject.mutate()}
            >
              {t("reject")}
            </button>
          </div>
          {approve.error ? <ErrorBox error={approve.error} /> : null}
          {reject.error ? <ErrorBox error={reject.error} /> : null}
        </div>
      ) : (
        <div className="card">
          <strong>{t(task.status)}</strong>
          {task.decision_note ? <p style={{ marginBottom: 0 }}>{task.decision_note}</p> : null}
        </div>
      )}
    </div>
  );
}

function Detail({ term, children }: { term: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="muted small">{term}</div>
      <div style={{ whiteSpace: "pre-wrap" }}>{children}</div>
    </div>
  );
}

// ---------------------------------------------------------------- Sources

export function SourcesView() {
  return (
    <RequireUser allow={isAdmin}>
      <Sources />
    </RequireUser>
  );
}

function Sources() {
  const { t, lang } = useApp();
  const qc = useQueryClient();
  const sources = useQuery({ queryKey: ["sources"], queryFn: () => api.sources() });
  const [tests, setTests] = useState<Record<string, SourceTestResult | Error>>({});
  const update = useMutation({
    mutationFn: (v: { id: string; patch: Partial<Source> }) => api.updateSource(v.id, v.patch),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sources"] }),
  });
  const test = useMutation({
    mutationFn: (id: string) => api.testSource(id),
    onSuccess: (r, id) => setTests((s) => ({ ...s, [id]: r })),
    onError: (e, id) => setTests((s) => ({ ...s, [id]: e as Error })),
  });

  return (
    <div className="stack">
      <h1>{t("sourceManager")}</h1>
      <Async query={sources}>
        {(rows) => (
          <div className="stack">
            {rows.map((s) => {
              const result = tests[s.id];
              return (
                <div key={s.id} className="card stack">
                  <div className="page-head" style={{ marginBottom: 0 }}>
                    <div>
                      <strong>{s.name}</strong>{" "}
                      <span className="badge">{s.kind.replace(/_/g, " ")}</span>{" "}
                      <span className={`badge ${s.trust === "official" ? "fact" : s.trust === "marketing" ? "sponsored" : ""}`}>
                        {s.trust}
                      </span>{" "}
                      <span className="badge">{s.method}</span>
                      {s.region ? <span className="badge">{s.region}</span> : null}
                      <div className="small">
                        <a href={s.url} target="_blank" rel="noopener noreferrer">
                          {s.url}
                        </a>
                      </div>
                    </div>
                    <div className="row">
                      <label className="check small">
                        <input
                          type="checkbox"
                          checked={s.robots_checked}
                          onChange={(e) => update.mutate({ id: s.id, patch: { robots_checked: e.target.checked } })}
                        />
                        {t("robotsChecked")}
                      </label>
                      <label className="check small">
                        <input
                          type="checkbox"
                          checked={s.enabled}
                          disabled={!s.robots_checked && !s.enabled}
                          onChange={(e) => update.mutate({ id: s.id, patch: { enabled: e.target.checked } })}
                        />
                        {t("enabled")}
                      </label>
                      <button className="btn small" disabled={test.isPending} onClick={() => test.mutate(s.id)}>
                        {t("testFetch")}
                      </button>
                    </div>
                  </div>
                  {s.terms_note ? <p className="small muted" style={{ margin: 0 }}>{s.terms_note}</p> : null}
                  <p className="small muted" style={{ margin: 0 }}>
                    {t("lastFetched")}: {formatDateTime(s.last_fetched_at, lang) || "–"}
                    {s.last_error ? (
                      <>
                        {" · "}
                        <span style={{ color: "var(--urgent-fg)" }}>
                          {t("lastError")}: {s.last_error}
                        </span>
                      </>
                    ) : null}
                  </p>
                  {result instanceof Error ? (
                    <ErrorBox error={result} />
                  ) : result ? (
                    <div className="small">
                      <span className={`badge ${result.robots_allowed ? "fact" : "urgent"}`}>
                        {result.robots_allowed ? t("robotsAllowed") : t("robotsBlocked")}
                      </span>
                      {result.error ? <span style={{ color: "var(--urgent-fg)" }}> {result.error}</span> : null}
                      <ul>
                        {result.documents.map((d) => (
                          <li key={d.url}>
                            <a href={d.url} target="_blank" rel="noopener noreferrer">
                              {d.title ?? d.url}
                            </a>{" "}
                            <span className="muted">{d.published ?? ""}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>
        )}
      </Async>
      {update.error ? <ErrorBox error={update.error} /> : null}
      <AddSource />
    </div>
  );
}

function AddSource() {
  const { t } = useApp();
  const qc = useQueryClient();
  const [form, setForm] = useState<SourceInput>({
    name: "",
    kind: "regulator",
    method: "rss",
    url: "",
    region: "",
    trust: "official",
    terms_note: "",
  });
  const create = useMutation({
    mutationFn: () => api.createSource({ ...form, region: form.region || null, terms_note: form.terms_note || null }),
    onSuccess: () => {
      setForm((f) => ({ ...f, name: "", url: "", terms_note: "" }));
      void qc.invalidateQueries({ queryKey: ["sources"] });
    },
  });
  const set = <K extends keyof SourceInput>(k: K, v: SourceInput[K]) => setForm((f) => ({ ...f, [k]: v }));
  return (
    <form
      className="card stack"
      onSubmit={(e) => {
        e.preventDefault();
        create.mutate();
      }}
    >
      <h2 style={{ margin: 0 }}>{t("addSource")}</h2>
      <div className="row">
        <label className="field">
          {t("name")}
          <input required minLength={3} value={form.name} onChange={(e) => set("name", e.target.value)} />
        </label>
        <label className="field" style={{ flex: 1 }}>
          {t("url")}
          <input required type="url" value={form.url} onChange={(e) => set("url", e.target.value)} />
        </label>
      </div>
      <div className="row">
        <label className="field">
          {t("kind")}
          <select value={form.kind} onChange={(e) => set("kind", e.target.value as SourceKind)}>
            {["regulator", "manufacturer", "recall_feed", "shortage_list", "trial_registry"].map((k) => (
              <option key={k} value={k}>
                {k.replace(/_/g, " ")}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          {t("method")}
          <select value={form.method} onChange={(e) => set("method", e.target.value as FetchMethod)}>
            {["api", "rss", "html"].map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
        </label>
        <label className="field">
          {t("trust")}
          <select value={form.trust} onChange={(e) => set("trust", e.target.value as SourceTrust)}>
            {["official", "secondary", "marketing"].map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
        </label>
        <label className="field">
          {t("region")}
          <input value={form.region ?? ""} maxLength={8} onChange={(e) => set("region", e.target.value)} />
        </label>
      </div>
      <label className="field">
        {t("termsNote")}
        <textarea value={form.terms_note ?? ""} onChange={(e) => set("terms_note", e.target.value)} />
      </label>
      <div>
        <button className="btn primary" type="submit" disabled={create.isPending}>
          {t("addSource")}
        </button>
      </div>
      {create.error ? <ErrorBox error={create.error} /> : null}
    </form>
  );
}

// ---------------------------------------------------------------- Pipeline runs

export function RunsView() {
  return (
    <RequireUser allow={isAdmin}>
      <Runs />
    </RequireUser>
  );
}

const RUN_KINDS: RunKind[] = ["daily", "recall_fast", "trend_weekly", "trend_monthly"];

function Runs() {
  const { t, lang } = useApp();
  const qc = useQueryClient();
  const [kind, setKind] = useState<RunKind>("daily");
  const runs = useQuery({
    queryKey: ["runs"],
    queryFn: () => api.pipelineRuns(undefined, 30),
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === "running") ? 3000 : false),
  });
  const start = useMutation({
    mutationFn: () => api.startRun(kind),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["runs"] }),
  });
  return (
    <div className="stack">
      <div className="page-head">
        <h1>{t("pipelineRuns")}</h1>
        <div className="row">
          <select aria-label={t("kind")} value={kind} onChange={(e) => setKind(e.target.value as RunKind)}>
            {RUN_KINDS.map((k) => (
              <option key={k} value={k}>
                {k.replace(/_/g, " ")}
              </option>
            ))}
          </select>
          <button className="btn primary" disabled={start.isPending} onClick={() => start.mutate()}>
            {t("startRun")}
          </button>
        </div>
      </div>
      {start.error ? <ErrorBox error={start.error} /> : null}
      <Async query={runs}>
        {(rows) =>
          rows.length === 0 ? (
            <Empty />
          ) : (
            <table className="data">
              <thead>
                <tr>
                  <th>{t("kind")}</th>
                  <th>{t("status")}</th>
                  <th>{t("started")}</th>
                  <th>{t("finished")}</th>
                  <th>Stats</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td>{r.kind.replace(/_/g, " ")}</td>
                    <td>
                      <span
                        className={`badge ${r.status === "succeeded" ? "fact" : r.status === "failed" ? "urgent" : "claim"}`}
                      >
                        {r.status}
                      </span>
                    </td>
                    <td className="small">{formatDateTime(r.started_at, lang)}</td>
                    <td className="small">{formatDateTime(r.finished_at, lang)}</td>
                    <td className="small">
                      {r.stats
                        ? Object.entries(r.stats)
                            .filter(([, v]) => v !== 0 && v !== "")
                            .map(([k, v]) => `${k.replace(/_/g, " ")}: ${v}`)
                            .join(" · ")
                        : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        }
      </Async>
    </div>
  );
}
