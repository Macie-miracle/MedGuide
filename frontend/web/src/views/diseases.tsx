"use client";

import {
  PATIENT_TYPE,
  SCIENCE,
  TREATMENT_CATEGORY,
  TREATMENT_GOAL,
  formatDate,
  label,
} from "@mediguide/core";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useApp } from "@/components/app-context";
import { Async, Citation, Empty } from "@/components/ui";
import { api } from "@/lib/api";
import { MedicineRow } from "./search";

export function DiseasesView() {
  const { t, lang } = useApp();
  const [q, setQ] = useState("");
  const diseases = useQuery({ queryKey: ["diseases", lang, q], queryFn: () => api.diseases(q || undefined) });
  const methods = useQuery({ queryKey: ["methods", lang], queryFn: () => api.treatmentMethods() });
  const topics = useQuery({ queryKey: ["topics", lang], queryFn: () => api.referenceTopics() });
  return (
    <div className="stack">
      <h1>{t("navDiseases")}</h1>
      <input
        type="search"
        aria-label={t("search")}
        placeholder={t("search")}
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      <Async query={diseases}>
        {(rows) =>
          rows.length === 0 ? (
            <Empty />
          ) : (
            <div className="grid">
              {rows.map((d) => (
                <Link key={d.id} href={`/diseases/${d.id}`} className="card" style={{ color: "inherit" }}>
                  <strong>{d.name}</strong>
                  <div className="muted small">ICD-11 {d.icd11_code}</div>
                </Link>
              ))}
            </div>
          )
        }
      </Async>

      <h2>{t("treatmentMethods")}</h2>
      <Async query={methods}>
        {(rows) => (
          <div className="grid">
            {rows.map((m) => (
              <div key={m.id} className="card">
                <strong>{label(TREATMENT_CATEGORY, m.category, lang)}</strong>
                <p className="small" style={{ margin: "4px 0 0" }}>{m.description}</p>
              </div>
            ))}
          </div>
        )}
      </Async>

      <h2>{t("referenceSciences")}</h2>
      <Async query={topics}>
        {(rows) => (
          <div className="stack">
            {rows.map((r) => (
              <details key={r.slug} className="card">
                <summary>
                  <strong>{r.title}</strong>{" "}
                  <span className="muted small">{label(SCIENCE, r.science, lang)}</span>
                </summary>
                <p style={{ whiteSpace: "pre-wrap" }}>{r.body}</p>
              </details>
            ))}
          </div>
        )}
      </Async>
    </div>
  );
}

export function DiseaseView() {
  const { id } = useParams<{ id: string }>();
  const { t, lang } = useApp();
  const disease = useQuery({ queryKey: ["disease", id, lang], queryFn: () => api.disease(id) });
  return (
    <Async query={disease}>
      {(d) => {
        const src = (sid: string | null) => d.sources.find((s) => s.id === sid) ?? null;
        return (
          <article className="stack">
            <div className="crumbs">
              <Link href="/diseases">{t("diseases")}</Link> › ICD-11 {d.icd11_code}
            </div>
            <h1>{d.name}</h1>
            {d.overview ? (
              <section className="card">
                <h2 style={{ marginTop: 0 }}>{t("overview")}</h2>
                <p>{d.overview}</p>
                {d.healing_stages ? (
                  <>
                    <h3>{t("healingStages")}</h3>
                    <p>{d.healing_stages}</p>
                  </>
                ) : null}
                {d.recovery_factors ? (
                  <>
                    <h3>{t("recoveryFactors")}</h3>
                    <p>{d.recovery_factors}</p>
                  </>
                ) : null}
              </section>
            ) : null}

            <section className="card">
              <h2 style={{ marginTop: 0 }}>{t("treatmentOptions")}</h2>
              {d.treatment_options.map((g) => (
                <div key={g.goal}>
                  <h3>{label(TREATMENT_GOAL, g.goal, lang)}</h3>
                  {g.options.map((o) => (
                    <div key={o.method} className="statement">
                      <strong>{label(TREATMENT_CATEGORY, o.category, lang)}</strong>
                      {o.notes ? <span> · {o.notes}</span> : null}
                      <div>
                        <Citation source={src(o.source_id)} verifiedOn={o.verified_on} />
                      </div>
                    </div>
                  ))}
                </div>
              ))}
            </section>

            {d.medicine_classes.length > 0 ? (
              <section className="stack">
                <h2>{t("medicineClasses")}</h2>
                {d.medicine_classes.map((c) => (
                  <div key={c.atc_code} className="stack">
                    <h3 style={{ margin: 0 }}>
                      <Link href={`/atc/${c.atc_code}`}>{c.atc_code}</Link> {c.name}{" "}
                      {c.line ? (
                        <span className="badge">
                          {c.line === "first" ? t("firstLine") : c.line === "second" ? t("secondLine") : c.line}
                        </span>
                      ) : null}
                    </h3>
                    <ul className="stack" style={{ listStyle: "none", padding: 0, margin: 0 }}>
                      {c.medicines.map((m) => (
                        <MedicineRow key={m.id} m={m} />
                      ))}
                    </ul>
                  </div>
                ))}
              </section>
            ) : null}

            {d.patient_guides.length > 0 ? (
              <section className="card">
                <h2 style={{ marginTop: 0 }}>{t("patientGuides")}</h2>
                <ul>
                  {d.patient_guides.map((g) => (
                    <li key={g.id}>
                      <Link href={`/guides#${g.patient_type}`}>
                        {label(PATIENT_TYPE, g.patient_type, lang)}: {g.title}
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}

            <section className="card">
              <h2 style={{ marginTop: 0 }}>{t("sources")}</h2>
              <ol>
                {d.sources.map((s) => (
                  <li key={s.id}>
                    <Citation source={s} />
                    {s.accessed_on ? (
                      <span className="muted small"> · {formatDate(s.accessed_on, lang)}</span>
                    ) : null}
                  </li>
                ))}
              </ol>
            </section>
          </article>
        );
      }}
    </Async>
  );
}

export function GuidesView() {
  const { t, lang } = useApp();
  const guides = useQuery({ queryKey: ["guides", lang], queryFn: () => api.patientGuides() });
  return (
    <div className="stack">
      <h1>{t("patientGuides")}</h1>
      <Async query={guides}>
        {(rows) => (
          <div className="grid">
            {rows.map((g) => (
              <section key={g.id} id={g.patient_type} className="card" style={{ scrollMarginTop: 80 }}>
                <span className="badge">{label(PATIENT_TYPE, g.patient_type, lang)}</span>
                <h2 style={{ marginTop: 8 }}>{g.title}</h2>
                <p style={{ whiteSpace: "pre-wrap" }}>{g.body}</p>
                <Citation source={g.source} verifiedOn={g.verified_on} />
              </section>
            ))}
          </div>
        )}
      </Async>
    </div>
  );
}
