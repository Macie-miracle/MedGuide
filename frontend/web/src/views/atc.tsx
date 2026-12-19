"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useApp } from "@/components/app-context";
import { Async, Empty } from "@/components/ui";
import { api } from "@/lib/api";
import { MedicineRow } from "./search";

export function AtcIndexView() {
  const { t, lang } = useApp();
  const groups = useQuery({ queryKey: ["atc", lang], queryFn: () => api.atcGroups() });
  return (
    <div className="stack">
      <h1>{t("atcGroups")}</h1>
      <Async query={groups}>
        {(rows) => (
          <div className="grid">
            {rows.map((g) => (
              <Link key={g.code} href={`/atc/${g.code}`} className="card" style={{ color: "inherit" }}>
                <div style={{ fontSize: "1.6rem", fontWeight: 800, color: "var(--brand)" }}>{g.code}</div>
                <div style={{ fontWeight: 600 }}>{g.name}</div>
                <div className="muted small">{t("medicinesCount", { count: g.medicine_count })}</div>
              </Link>
            ))}
          </div>
        )}
      </Async>
    </div>
  );
}

export function AtcNodeView() {
  const { code } = useParams<{ code: string }>();
  const { t, lang } = useApp();
  const node = useQuery({ queryKey: ["atc", lang, code], queryFn: () => api.atcNode(code) });
  const meds = useQuery({
    queryKey: ["atc-meds", lang, code],
    queryFn: () => api.atcMedicines(code, 1, 100),
  });
  return (
    <Async query={node}>
      {(n) => (
        <div className="stack">
          <div className="crumbs">
            <Link href="/atc">ATC</Link>
            {n.path.map((p) => (
              <span key={p.code}>
                {" › "}
                <Link href={`/atc/${p.code}`}>{p.code}</Link>
              </span>
            ))}
          </div>
          <h1>
            {n.code} · {n.name}
          </h1>
          {n.children.length > 0 ? (
            <div className="grid">
              {n.children.map((c) => (
                <Link key={c.code} href={`/atc/${c.code}`} className="card" style={{ color: "inherit" }}>
                  <strong style={{ color: "var(--brand)" }}>{c.code}</strong> {c.name}
                  <div className="muted small">{t("medicinesCount", { count: c.medicine_count })}</div>
                </Link>
              ))}
            </div>
          ) : null}
          <h2>{t("medicinesInGroup")}</h2>
          <Async query={meds}>
            {(data) =>
              data.items.length === 0 ? (
                <Empty />
              ) : (
                <ul className="stack" style={{ listStyle: "none", padding: 0, margin: 0 }}>
                  {data.items.map((m) => (
                    <MedicineRow key={m.id} m={m} />
                  ))}
                </ul>
              )
            }
          </Async>
        </div>
      )}
    </Async>
  );
}
