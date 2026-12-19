"use client";

import { EVENT_TYPE, formatDate, label, type Lang } from "@mediguide/core";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useApp } from "@/components/app-context";
import { Async, Empty, Segmented } from "@/components/ui";
import { api } from "@/lib/api";

interface Bar {
  key: string;
  name: string;
  value: number;
  previous?: number;
}

/**
 * Horizontal bar chart for one series: one hue, bars sorted by size, value at the tip,
 * a tooltip on hover or focus, and a table view for screen readers and exact reading.
 */
export function BarChart({ title, bars, lang }: { title: string; bars: Bar[]; lang: Lang }) {
  const { t } = useApp();
  const [table, setTable] = useState(false);
  const sorted = [...bars].sort((a, b) => b.value - a.value);
  const max = Math.max(1, ...sorted.map((b) => b.value));
  const fmt = new Intl.NumberFormat(lang === "km" ? "km-KH" : "en-GB");
  return (
    <section className="card stack" aria-label={title}>
      <div className="page-head" style={{ marginBottom: 0 }}>
        <h3 style={{ margin: 0 }}>{title}</h3>
        <button className="btn small" aria-pressed={table} onClick={() => setTable((v) => !v)}>
          {table ? "Chart" : "Table"}
        </button>
      </div>
      {sorted.length === 0 ? (
        <Empty />
      ) : table ? (
        <table className="data">
          <thead>
            <tr>
              <th scope="col">{title}</th>
              <th scope="col">{t("totalEvents")}</th>
              <th scope="col">{t("previousPeriod")}</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((b) => (
              <tr key={b.key}>
                <td>{b.name}</td>
                <td>{fmt.format(b.value)}</td>
                <td>{b.previous === undefined ? "–" : fmt.format(b.previous)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className="bars" role="list">
          {sorted.map((b) => {
            const tip = `${b.name}: ${fmt.format(b.value)}${
              b.previous === undefined ? "" : ` (${t("previousPeriod")}: ${fmt.format(b.previous)})`
            }`;
            return (
              <div key={b.key} className="bar-row" role="listitem" tabIndex={0} title={tip} aria-label={tip}>
                <span>{b.name}</span>
                <span className="bar-track">
                  <span className="bar" style={{ width: `${(b.value / max) * 85}%` }} />
                  <span className="bar-value">{fmt.format(b.value)}</span>
                </span>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

function delta(now: number, before: number) {
  const d = now - before;
  if (d === 0) return "±0";
  return d > 0 ? `+${d}` : `${d}`;
}

export function TrendsView() {
  const { t, lang, mode } = useApp();
  const [period, setPeriod] = useState<"week" | "month">("week");
  const atc = useQuery({ queryKey: ["atc", lang], queryFn: () => api.atcGroups() });
  const report = useQuery({
    queryKey: ["trends", lang, mode, period],
    queryFn: () => api.trends(period, mode),
  });
  const atcName = (code: string) => atc.data?.find((g) => g.code === code)?.name ?? code;

  return (
    <div className="stack">
      <div className="page-head">
        <h1>{t("trends")}</h1>
        <Segmented
          ariaLabel={t("trends")}
          value={period}
          onChange={setPeriod}
          options={[
            { value: "week", label: t("week") },
            { value: "month", label: t("month") },
          ]}
        />
      </div>
      <Async query={report}>
        {(r) => {
          if (!r) return <Empty text={t("noTrends")} />;
          const m = r.metrics;
          const head = (
            <p className="muted small" style={{ margin: 0 }}>
              {formatDate(r.period_start, lang)} · {r.narrative}
            </p>
          );
          if (!m) {
            return (
              <div className="stack">
                {head}
                <p className="muted">{t("trendsProOnly")}</p>
              </div>
            );
          }
          const prev = m.previous;
          return (
            <div className="stack">
              {head}
              <div className="tiles">
                <div className="card tile">
                  <div className="muted small">{t("totalEvents")}</div>
                  <div className="num">{m.total}</div>
                  <div className="muted small">
                    {t("vsPrevious", { delta: delta(m.total, prev.total) })}
                  </div>
                </div>
                <div className="card tile">
                  <div className="muted small">{t("urgentEvents")}</div>
                  <div className="num">{m.urgent}</div>
                  <div className="muted small">
                    {t("vsPrevious", { delta: delta(m.urgent, prev.urgent) })}
                  </div>
                </div>
              </div>
              <BarChart
                lang={lang}
                title={t("byAtcGroup")}
                bars={Object.entries(m.by_atc_group).map(([k, v]) => ({
                  key: k,
                  name: `${k} · ${atcName(k)}`,
                  value: v,
                  previous: prev.by_atc_group[k] ?? 0,
                }))}
              />
              <BarChart
                lang={lang}
                title={t("byEventType")}
                bars={Object.entries(m.by_event_type).map(([k, v]) => ({
                  key: k,
                  name: label(EVENT_TYPE, k, lang),
                  value: v,
                  previous: prev.by_event_type[k] ?? 0,
                }))}
              />
              <BarChart
                lang={lang}
                title={t("topMedicines")}
                bars={Object.entries(m.top_medicines).map(([k, v]) => ({
                  key: k,
                  name: k,
                  value: v,
                  previous: prev.top_medicines[k] ?? 0,
                }))}
              />
            </div>
          );
        }}
      </Async>
    </div>
  );
}
