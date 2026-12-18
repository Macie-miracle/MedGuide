"use client";

import {
  CONFIDENCE,
  EVENT_TYPE,
  SEVERITY,
  SEVERITY_COLORS,
  formatDate,
  hostOf,
  label,
  type NewsItem,
  type Severity,
  type SourceRef,
} from "@mediguide/core";
import Link from "next/link";
import { useApp } from "./app-context";

export function Loading() {
  const { t } = useApp();
  return (
    <p className="muted" role="status">
      {t("loading")}
    </p>
  );
}

export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useApp();
  const message = error instanceof Error ? error.message : t("error");
  return (
    <div className="alert-error" role="alert">
      <p style={{ margin: 0 }}>{message || t("error")}</p>
      {onRetry ? (
        <button className="btn small" onClick={onRetry} style={{ marginTop: 8 }}>
          {t("retry")}
        </button>
      ) : null}
    </div>
  );
}

export function Empty({ text }: { text?: string }) {
  const { t } = useApp();
  return <p className="muted">{text ?? t("empty")}</p>;
}

/** Shows loading, error or children for a TanStack query result. */
export function Async<T>({
  query,
  children,
}: {
  query: { data: T | undefined; isLoading: boolean; error: unknown; refetch: () => unknown };
  children: (data: T) => React.ReactNode;
}) {
  if (query.isLoading) return <Loading />;
  if (query.error) return <ErrorBox error={query.error} onRetry={() => query.refetch()} />;
  if (query.data === undefined) return null;
  return <>{children(query.data)}</>;
}

export function SeverityBadge({ severity }: { severity: Severity | null | undefined }) {
  const { lang } = useApp();
  if (!severity) return null;
  const c = SEVERITY_COLORS[severity];
  return (
    <span className="sev" style={{ color: c.fg, background: c.bg }}>
      {label(SEVERITY, severity, lang)}
    </span>
  );
}

/** "Source · verified 16 Dec 2026", linking to the original document. */
export function Citation({
  source,
  verifiedOn,
}: {
  source: SourceRef | null | undefined;
  verifiedOn?: string | null;
}) {
  const { t, lang } = useApp();
  return (
    <span className="cite">
      {source?.url ? (
        <a href={source.url} target="_blank" rel="noopener noreferrer">
          {source.title}
        </a>
      ) : (
        (source?.title ?? t("readSource"))
      )}
      {verifiedOn ? ` · ${t("verifiedOn", { date: formatDate(verifiedOn, lang) })}` : null}
    </span>
  );
}

export function NewsCard({ item }: { item: NewsItem }) {
  const { t, lang } = useApp();
  const classes = ["card", "news", item.is_urgent ? "urgent" : "", item.is_sponsored ? "sponsored" : ""];
  return (
    <article className={classes.join(" ")}>
      <div className="row">
        <span className={`badge ${item.is_urgent ? "urgent" : ""}`}>
          {label(EVENT_TYPE, item.event_type, lang)}
        </span>
        {item.is_sponsored ? (
          <span className="badge sponsored" title={t("sponsoredHint")}>
            {t("sponsored")}
          </span>
        ) : null}
        {item.claim_type ? (
          <span className={`badge ${item.claim_type === "regulatory_fact" ? "fact" : "claim"}`}>
            {item.claim_type === "regulatory_fact" ? t("regulatoryFact") : t("marketingClaim")}
          </span>
        ) : null}
        {item.confidence ? (
          <span className="badge">
            {t("confidence")}: {label(CONFIDENCE, item.confidence, lang)}
          </span>
        ) : null}
        {item.region ? <span className="badge">{item.region}</span> : null}
      </div>
      <h3>
        {item.medicine_id ? (
          <Link href={`/medicines/${item.medicine_id}`}>{item.headline}</Link>
        ) : (
          item.headline
        )}
      </h3>
      <p style={{ margin: 0 }}>{item.summary}</p>
      <div className="cite">
        {item.event_date ? `${formatDate(item.event_date, lang)} · ` : ""}
        {t("sources")}:{" "}
        {item.sources.map((url, i) => (
          <span key={url}>
            {i > 0 ? ", " : ""}
            <a href={url} target="_blank" rel="noopener noreferrer">
              {hostOf(url)}
            </a>
          </span>
        ))}
      </div>
    </article>
  );
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  ariaLabel,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
  ariaLabel: string;
}) {
  return (
    <div className="seg" role="group" aria-label={ariaLabel}>
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={o.value === value}
          onClick={() => onChange(o.value)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
