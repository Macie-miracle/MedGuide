"use client";

import {
  ALPHABET,
  LEGAL_STATUS,
  TECHNOLOGY,
  label,
  type LegalStatus,
  type MedicineSummary,
  type TechnologyType,
} from "@mediguide/core";
import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useApp } from "@/components/app-context";
import { Async, Citation, Empty, ErrorBox, SeverityBadge } from "@/components/ui";
import { api } from "@/lib/api";

const PAGE_SIZE = 20;

export function MedicineRow({
  m,
  action,
}: {
  m: MedicineSummary;
  action?: React.ReactNode;
}) {
  const { t, lang } = useApp();
  return (
    <li className="card row" style={{ justifyContent: "space-between" }}>
      <div>
        <Link href={`/medicines/${m.id}`} style={{ fontWeight: 600 }}>
          {m.generic_name}
        </Link>
        <div className="muted small">
          {[m.drug_class, m.atc_codes.join(", ")].filter(Boolean).join(" · ")}
        </div>
      </div>
      <div className="row">
        <span className="badge">{label(LEGAL_STATUS, m.legal_status, lang)}</span>
        {m.who_essential ? <span className="badge fact">{t("whoEssential")}</span> : null}
        {action}
      </div>
    </li>
  );
}

export function SearchView() {
  const { t, lang, canPro } = useApp();
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const q = params.get("q") ?? "";
  const letter = params.get("letter") ?? "";
  const legal = (params.get("legal_status") ?? "") as LegalStatus | "";
  const tech = (params.get("technology_type") ?? "") as TechnologyType | "";
  const disease = params.get("disease") ?? "";
  const page = Math.max(1, Number(params.get("page") ?? "1") || 1);
  const [picked, setPicked] = useState<MedicineSummary[]>([]);

  const setParams = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(changes)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    if (!("page" in changes)) next.delete("page");
    router.replace(`${pathname}?${next.toString()}`);
  };

  const results = useQuery({
    queryKey: ["medicines", lang, q, letter, legal, tech, disease, page],
    queryFn: () =>
      api.medicines({
        q: q || undefined,
        letter: letter || undefined,
        legal_status: legal || undefined,
        technology_type: tech || undefined,
        disease: disease || undefined,
        page,
        size: PAGE_SIZE,
      }),
    placeholderData: keepPreviousData,
  });

  return (
    <div className="stack">
      <h1>{t("navSearch")}</h1>
      <SearchBox key={q} initial={q} onSearch={(text) => setParams({ q: text, letter: "" })} />

      <div className="letters" role="group" aria-label="A–Z">
        <button type="button" aria-pressed={!letter} onClick={() => setParams({ letter: "" })}>
          {t("allLetters")}
        </button>
        {ALPHABET.map((l) => (
          <button
            key={l}
            type="button"
            aria-pressed={letter === l}
            onClick={() => setParams({ letter: l, q: "" })}
          >
            {l}
          </button>
        ))}
      </div>

      <div className="row">
        <label className="field">
          {t("legalStatus")}
          <select value={legal} onChange={(e) => setParams({ legal_status: e.target.value })}>
            <option value="">{t("any")}</option>
            {Object.keys(LEGAL_STATUS).map((v) => (
              <option key={v} value={v}>
                {label(LEGAL_STATUS, v, lang)}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          {t("technology")}
          <select value={tech} onChange={(e) => setParams({ technology_type: e.target.value })}>
            <option value="">{t("any")}</option>
            {Object.keys(TECHNOLOGY).map((v) => (
              <option key={v} value={v}>
                {label(TECHNOLOGY, v, lang)}
              </option>
            ))}
          </select>
        </label>
        {disease ? (
          <span className="badge">
            ICD-11 {disease}{" "}
            <button className="btn small" onClick={() => setParams({ disease: "" })} aria-label="Clear">
              ×
            </button>
          </span>
        ) : null}
      </div>

      <Async query={results}>
        {(data) => (
          <>
            <p className="muted small">{t("results", { count: data.total })}</p>
            {data.items.length === 0 ? (
              <Empty />
            ) : (
              <ul className="stack" style={{ listStyle: "none", padding: 0, margin: 0 }}>
                {data.items.map((m) => (
                  <MedicineRow
                    key={m.id}
                    m={m}
                    action={
                      canPro && !picked.some((p) => p.id === m.id) ? (
                        <button
                          className="btn small"
                          onClick={() => setPicked((p) => [...p, m])}
                          aria-label={`${t("checkInteractions")}: ${m.generic_name}`}
                        >
                          + {t("interactions")}
                        </button>
                      ) : null
                    }
                  />
                ))}
              </ul>
            )}
            {data.total > PAGE_SIZE ? (
              <div className="row">
                <button
                  className="btn small"
                  disabled={page <= 1}
                  onClick={() => setParams({ page: String(page - 1) })}
                >
                  ‹
                </button>
                <span className="small muted">
                  {page} / {Math.ceil(data.total / PAGE_SIZE)}
                </span>
                <button
                  className="btn small"
                  disabled={page * PAGE_SIZE >= data.total}
                  onClick={() => setParams({ page: String(page + 1) })}
                >
                  ›
                </button>
              </div>
            ) : null}
          </>
        )}
      </Async>

      {canPro ? <InteractionChecker picked={picked} setPicked={setPicked} /> : null}
    </div>
  );
}

function SearchBox({ initial, onSearch }: { initial: string; onSearch: (q: string) => void }) {
  const { t } = useApp();
  const [text, setText] = useState(initial);
  return (
    <form
      className="row"
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        onSearch(text.trim());
      }}
    >
      <input
        type="search"
        aria-label={t("search")}
        placeholder={t("searchPlaceholder")}
        value={text}
        onChange={(e) => setText(e.target.value)}
        style={{ flex: 1, minWidth: 220 }}
      />
      <button className="btn primary" type="submit">
        {t("search")}
      </button>
    </form>
  );
}

function InteractionChecker({
  picked,
  setPicked,
}: {
  picked: MedicineSummary[];
  setPicked: (fn: (p: MedicineSummary[]) => MedicineSummary[]) => void;
}) {
  const { t } = useApp();
  const check = useMutation({ mutationFn: (ids: string[]) => api.checkInteractions(ids) });
  return (
    <section className="card stack" aria-labelledby="ix-h">
      <h2 id="ix-h" style={{ margin: 0 }}>
        {t("checkInteractions")}
      </h2>
      <p className="muted small" style={{ margin: 0 }}>
        {t("checkInteractionsHint")}
      </p>
      <div className="row">
        {picked.map((m) => (
          <span key={m.id} className="badge">
            {m.generic_name}
            <button
              className="btn small"
              aria-label={`${t("delete")} ${m.generic_name}`}
              onClick={() => setPicked((p) => p.filter((x) => x.id !== m.id))}
            >
              ×
            </button>
          </span>
        ))}
      </div>
      <div>
        <button
          className="btn primary"
          disabled={picked.length < 2 || check.isPending}
          onClick={() => check.mutate(picked.map((m) => m.id))}
        >
          {t("checkInteractions")}
        </button>
      </div>
      {check.error ? <ErrorBox error={check.error} /> : null}
      {check.data ? (
        <div className="stack">
          {check.data.interactions.length === 0 ? (
            <p>{t("noInteractionsFound")}</p>
          ) : (
            check.data.interactions.map((ix) => (
              <div key={ix.medicines.join("+")} className="statement">
                <div className="row">
                  <strong>{ix.medicines.join(" + ")}</strong>
                  <SeverityBadge severity={ix.severity} />
                </div>
                <p style={{ margin: "4px 0" }}>{ix.effect}</p>
                {ix.management ? (
                  <p style={{ margin: "4px 0" }}>
                    <strong>{t("management")}:</strong> {ix.management}
                  </p>
                ) : null}
                <Citation source={ix.source} verifiedOn={ix.verified_on} />
              </div>
            ))
          )}
          <p className="muted small">{check.data.note}</p>
        </div>
      ) : null}
    </section>
  );
}
