"use client";

import {
  LEGAL_STATUS,
  POPULATION,
  STATEMENT_KIND,
  TECHNOLOGY,
  formatDate,
  formatDateTime,
  label,
  severityRank,
  type MedicineDetail,
  type SourceRef,
  type StatementKind,
} from "@mediguide/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useApp } from "@/components/app-context";
import { Async, Citation, ErrorBox, SeverityBadge } from "@/components/ui";
import { api } from "@/lib/api";

const STATEMENT_ORDER: StatementKind[] = [
  "contraindication",
  "warning",
  "side_effect",
  "dosing_note",
  "storage",
];

export function MedicineView() {
  const { id } = useParams<{ id: string }>();
  const { lang, mode } = useApp();
  const query = useQuery({
    queryKey: ["medicine", id, lang, mode],
    queryFn: () => api.medicine(id, mode),
  });
  return <Async query={query}>{(m) => <MedicineBody m={m} />}</Async>;
}

function MedicineBody({ m }: { m: MedicineDetail }) {
  const { t, lang, user } = useApp();
  const sources = new Map<string, SourceRef>(m.sources.map((s) => [s.id, s]));
  const src = (id: string) => sources.get(id) ?? null;

  return (
    <article className="stack">
      <div className="crumbs">
        {m.atc[0]?.path.map((step, i) => (
          <span key={step.code}>
            {i > 0 ? " › " : ""}
            <Link href={`/atc/${step.code}`}>
              {step.code} {i < m.atc[0].path.length - 1 ? step.name : ""}
            </Link>
          </span>
        ))}
      </div>
      <div className="page-head">
        <h1 style={{ textTransform: "capitalize" }}>{m.generic_name}</h1>
        {user ? <SubscribeButton atc={m.atc_codes[0]?.slice(0, 1)} /> : null}
      </div>
      <div className="row">
        <span className="badge">{label(LEGAL_STATUS, m.legal_status, lang)}</span>
        <span className="badge">{label(TECHNOLOGY, m.technology_type, lang)}</span>
        {m.who_essential ? <span className="badge fact">{t("whoEssential")}</span> : null}
        {m.last_verified_on ? (
          <span className="muted small">
            {t("verifiedOn", { date: formatDate(m.last_verified_on, lang) })} ·{" "}
            {t("version", { n: m.version })}
          </span>
        ) : null}
      </div>
      {m.public_note ? <p className="disclaimer">{m.public_note}</p> : null}

      <section className="card">
        <h2 style={{ marginTop: 0 }}>{t("overview")}</h2>
        <dl style={{ margin: 0 }}>
          {m.drug_class ? <Field term={t("drugClass")}>{m.drug_class}</Field> : null}
          {m.mechanism_of_action ? (
            <Field term={t("mechanism")}>{m.mechanism_of_action}</Field>
          ) : null}
          {m.chemical_family ? <Field term={t("chemicalFamily")}>{m.chemical_family}</Field> : null}
          <Field term={t("atcCodes")}>{m.atc_codes.join(", ")}</Field>
        </dl>
      </section>

      {m.indications.length > 0 ? (
        <section className="card">
          <h2 style={{ marginTop: 0 }}>{t("indications")}</h2>
          {m.indications.map((ind) => (
            <div key={ind.icd11_code} className="statement">
              <Link href={`/search?disease=${ind.icd11_code}`}>
                {ind.disease ?? ind.text} (ICD-11 {ind.icd11_code})
              </Link>
              <div>
                <Citation source={src(ind.source_id)} verifiedOn={ind.verified_on} />
              </div>
            </div>
          ))}
        </section>
      ) : null}

      {m.products.length > 0 || m.brands.length > 0 ? (
        <section className="card">
          <h2 style={{ marginTop: 0 }}>{t("forms")}</h2>
          <ul>
            {m.products.map((p) => (
              <li key={`${p.dosage_form}-${p.strength}-${p.route}`}>
                {p.strength} · {p.dosage_form.replace(/_/g, " ")} · {p.route}
              </li>
            ))}
          </ul>
          {m.brands.length > 0 ? (
            <>
              <h3>{t("brands")}</h3>
              <ul>
                {m.brands.map((b) => (
                  <li key={b.name}>
                    {b.name}
                    {b.manufacturer ? ` (${b.manufacturer})` : ""}{" "}
                    {b.sponsored ? (
                      <span className="badge sponsored" title={t("sponsoredHint")}>
                        {t("sponsored")}
                      </span>
                    ) : null}
                  </li>
                ))}
              </ul>
            </>
          ) : null}
        </section>
      ) : null}

      {STATEMENT_ORDER.filter((k) => m.statements[k]?.length).map((kind) => (
        <section key={kind} className="card">
          <h2 style={{ marginTop: 0 }}>{label(STATEMENT_KIND, kind, lang)}</h2>
          {[...(m.statements[kind] ?? [])]
            .sort((a, b) => severityRank(a.severity) - severityRank(b.severity))
            .map((s) => (
              <div key={s.text} className="statement">
                <div className="row">
                  <SeverityBadge severity={s.severity} />
                  <span>{s.text}</span>
                </div>
                <Citation source={src(s.source_id)} verifiedOn={s.verified_on} />
              </div>
            ))}
        </section>
      ))}

      {Object.keys(m.special_populations).length > 0 ? (
        <section className="card">
          <h2 style={{ marginTop: 0 }}>{t("specialPopulations")}</h2>
          {Object.entries(m.special_populations).map(([pop, items]) => (
            <div key={pop}>
              <h3>{label(POPULATION, pop, lang)}</h3>
              {items?.map((s) => (
                <div key={s.text} className="statement">
                  <div className="row">
                    <SeverityBadge severity={s.severity} />
                    <span>{s.text}</span>
                  </div>
                  <Citation source={src(s.source_id)} verifiedOn={s.verified_on} />
                </div>
              ))}
            </div>
          ))}
        </section>
      ) : null}

      {m.interactions.length > 0 ? (
        <section className="card">
          <h2 style={{ marginTop: 0 }}>{t("interactions")}</h2>
          {[...m.interactions]
            .sort((a, b) => severityRank(a.severity) - severityRank(b.severity))
            .map((ix) => (
              <div key={ix.with.id} className="statement">
                <div className="row">
                  <Link href={`/medicines/${ix.with.id}`} style={{ fontWeight: 600 }}>
                    {ix.with.generic_name}
                  </Link>
                  <SeverityBadge severity={ix.severity} />
                </div>
                <p style={{ margin: "4px 0" }}>{ix.effect}</p>
                {ix.management ? (
                  <p style={{ margin: "4px 0" }}>
                    <strong>{t("management")}:</strong> {ix.management}
                  </p>
                ) : null}
                <Citation source={src(ix.source_id)} verifiedOn={ix.verified_on} />
              </div>
            ))}
        </section>
      ) : null}

      <section className="card">
        <h2 style={{ marginTop: 0 }}>{t("sources")}</h2>
        <ol>
          {m.sources.map((s) => (
            <li key={s.id}>
              <Citation source={s} />
              {s.publisher ? <span className="muted small"> · {s.publisher}</span> : null}
            </li>
          ))}
        </ol>
      </section>

      {user ? <Versions id={m.id} /> : null}
    </article>
  );
}

function Field({ term, children }: { term: string; children: React.ReactNode }) {
  return (
    <div style={{ marginBottom: 8 }}>
      <dt className="muted small">{term}</dt>
      <dd style={{ margin: 0 }}>{children}</dd>
    </div>
  );
}

function Versions({ id }: { id: string }) {
  const { t, lang } = useApp();
  const versions = useQuery({ queryKey: ["versions", id], queryFn: () => api.medicineVersions(id) });
  return (
    <section className="card">
      <h2 style={{ marginTop: 0 }}>{t("versionHistory")}</h2>
      <Async query={versions}>
        {(rows) => (
          <table className="data">
            <tbody>
              {rows.map((v) => (
                <tr key={v.version_no}>
                  <td>{t("version", { n: v.version_no })}</td>
                  <td>{formatDateTime(v.created_at, lang)}</td>
                  <td className="small muted">{v.changed_fields.join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Async>
    </section>
  );
}

/** Follow this medicine's ATC main group for alerts. */
function SubscribeButton({ atc }: { atc: string | undefined }) {
  const { t } = useApp();
  const qc = useQueryClient();
  const subs = useQuery({ queryKey: ["subscriptions"], queryFn: () => api.subscriptions() });
  const add = useMutation({
    mutationFn: () => api.subscribe({ target: "atc_group", target_value: atc!, channels: ["in_app", "push"] }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["subscriptions"] }),
  });
  if (!atc) return null;
  const on = subs.data?.some((s) => s.target === "atc_group" && s.target_value === atc);
  return (
    <div>
      <button className="btn" disabled={on || add.isPending} onClick={() => add.mutate()}>
        {on ? `✓ ${t("subscribed")}` : `${t("subscribe")} (ATC ${atc})`}
      </button>
      {add.error ? <ErrorBox error={add.error} /> : null}
    </div>
  );
}
