"use client";

import { EVENT_TYPE, formatDate, formatDateTime, label } from "@mediguide/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useApp } from "@/components/app-context";
import { Async, Empty, NewsCard } from "@/components/ui";
import { api } from "@/lib/api";

export function HomeView() {
  const { t, lang, mode, user } = useApp();
  const alerts = useQuery({
    queryKey: ["alerts", lang, mode],
    queryFn: () => api.activeAlerts(mode),
  });
  const digest = useQuery({ queryKey: ["digest", lang, mode], queryFn: () => api.digest(mode) });

  return (
    <div className="stack">
      <section aria-labelledby="alerts-h">
        <h1 id="alerts-h">{t("urgentAlerts")}</h1>
        <Async query={alerts}>
          {(data) =>
            data.items.length === 0 ? (
              <Empty text={t("noAlerts")} />
            ) : (
              <div className="stack">
                {data.items.map((item) => (
                  <NewsCard key={item.id} item={item} />
                ))}
              </div>
            )
          }
        </Async>
      </section>

      {user ? <MyNotifications /> : null}

      <section aria-labelledby="digest-h">
        <div className="page-head">
          <h2 id="digest-h">{t("todayDigest")}</h2>
          {digest.data ? (
            <span className="muted small">{formatDate(digest.data.date, lang)}</span>
          ) : null}
        </div>
        <Async query={digest}>
          {(d) =>
            d.count === 0 ? (
              <Empty text={t("noDigest")} />
            ) : (
              <div className="stack">
                {d.sections.map((s) => (
                  <div key={s.event_type} className="stack">
                    <h3>{label(EVENT_TYPE, s.event_type, lang)}</h3>
                    {s.items.map((item) => (
                      <NewsCard key={item.id} item={item} />
                    ))}
                  </div>
                ))}
                {d.sponsored.length > 0 ? (
                  <div className="stack">
                    <h3>{t("sponsored")}</h3>
                    <p className="muted small">{t("sponsoredHint")}</p>
                    {d.sponsored.map((item) => (
                      <NewsCard key={item.id} item={item} />
                    ))}
                  </div>
                ) : null}
              </div>
            )
          }
        </Async>
      </section>
    </div>
  );
}

function MyNotifications() {
  const { t, lang } = useApp();
  const qc = useQueryClient();
  const feed = useQuery({
    queryKey: ["notifications", lang],
    queryFn: () => api.notifications(true, 10),
  });
  const read = useMutation({
    mutationFn: (id: string) => api.markRead(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });
  if (!feed.data || feed.data.items.length === 0) return null;
  return (
    <section className="card" aria-labelledby="notes-h">
      <h2 id="notes-h" style={{ marginTop: 0 }}>
        {t("notifications")} <span className="badge urgent">{feed.data.unread}</span>
      </h2>
      <ul className="stack" style={{ listStyle: "none", padding: 0, margin: 0 }}>
        {feed.data.items.map((n) => (
          <li key={n.id} className="row" style={{ justifyContent: "space-between" }}>
            <span>
              {n.item.medicine_id ? (
                <Link href={`/medicines/${n.item.medicine_id}`}>{n.item.headline}</Link>
              ) : (
                n.item.headline
              )}{" "}
              <span className="muted small">{formatDateTime(n.queued_at, lang)}</span>
            </span>
            <button className="btn small" onClick={() => read.mutate(n.id)}>
              {t("markRead")}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
