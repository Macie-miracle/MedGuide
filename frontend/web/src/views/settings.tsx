"use client";

import {
  CHANNEL,
  ROLE,
  SUBSCRIPTION_TARGET,
  label,
  type Channel,
  type ConsentKind,
  type Mode,
  type SubscriptionTarget,
} from "@mediguide/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useApp } from "@/components/app-context";
import { RequireUser } from "@/components/shell";
import { Async, Empty, ErrorBox } from "@/components/ui";
import { api } from "@/lib/api";

const CHANNELS: Channel[] = ["in_app", "push", "email"];
const CONSENTS: ConsentKind[] = ["store_chat_history", "health_data", "marketing_email"];

export function SettingsView() {
  return (
    <RequireUser>
      <div className="stack">
        <Profile />
        <Subscriptions />
        <Privacy />
      </div>
    </RequireUser>
  );
}

function Profile() {
  const { t, lang, setLang, user, canPro } = useApp();
  const qc = useQueryClient();
  const [name, setName] = useState(user?.full_name ?? "");
  const save = useMutation({
    mutationFn: (body: { full_name?: string; locale?: "en" | "km"; default_mode?: Mode }) =>
      api.updateMe(body),
    onSuccess: (u) => qc.setQueryData(["session"], u),
  });
  if (!user) return null;
  return (
    <section className="card stack">
      <h1 style={{ margin: 0 }}>{t("settings")}</h1>
      <p className="muted small" style={{ margin: 0 }}>
        {t("signedInAs", { email: user.email })} · {label(ROLE, user.role, lang)}
      </p>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate({ full_name: name });
        }}
      >
        <label className="field">
          {t("fullName")}
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={200} />
        </label>
        <button className="btn" type="submit" style={{ alignSelf: "flex-end" }}>
          {t("save")}
        </button>
      </form>
      <div className="row">
        <label className="field">
          {t("language")}
          <select
            value={lang}
            onChange={(e) => {
              const v = e.target.value as "en" | "km";
              setLang(v);
              save.mutate({ locale: v });
            }}
          >
            <option value="en">English</option>
            <option value="km">ខ្មែរ</option>
          </select>
        </label>
        {canPro ? (
          <label className="field">
            {t("mode")}
            <select
              value={user.default_mode}
              onChange={(e) => save.mutate({ default_mode: e.target.value as Mode })}
            >
              <option value="professional">{t("modeProfessional")}</option>
              <option value="public">{t("modePublic")}</option>
            </select>
          </label>
        ) : null}
      </div>
      {save.error ? <ErrorBox error={save.error} /> : null}
    </section>
  );
}

function Subscriptions() {
  const { t, lang } = useApp();
  const qc = useQueryClient();
  const subs = useQuery({ queryKey: ["subscriptions"], queryFn: () => api.subscriptions() });
  const atc = useQuery({ queryKey: ["atc", lang], queryFn: () => api.atcGroups() });
  const diseases = useQuery({ queryKey: ["diseases", lang, ""], queryFn: () => api.diseases() });
  const [target, setTarget] = useState<SubscriptionTarget>("atc_group");
  const [value, setValue] = useState("");
  const [channels, setChannels] = useState<Channel[]>(["in_app", "push"]);
  const [urgentOnly, setUrgentOnly] = useState(false);
  const refresh = () => qc.invalidateQueries({ queryKey: ["subscriptions"] });

  const add = useMutation({
    mutationFn: () => api.subscribe({ target, target_value: value.trim(), channels, urgent_only: urgentOnly }),
    onSuccess: () => {
      setValue("");
      void refresh();
    },
  });
  const update = useMutation({
    mutationFn: (v: { id: string; channels?: Channel[]; urgent_only?: boolean }) =>
      api.updateSubscription(v.id, { channels: v.channels, urgent_only: v.urgent_only }),
    onSuccess: () => void refresh(),
  });
  const remove = useMutation({ mutationFn: (id: string) => api.unsubscribe(id), onSuccess: () => void refresh() });

  const toggle = (list: Channel[], c: Channel) =>
    list.includes(c) ? list.filter((x) => x !== c) : [...list, c];

  return (
    <section className="card stack">
      <h2 style={{ margin: 0 }}>{t("alertSubscriptions")}</h2>
      <Async query={subs}>
        {(rows) =>
          rows.length === 0 ? (
            <Empty />
          ) : (
            <table className="data">
              <thead>
                <tr>
                  <th>{t("target")}</th>
                  <th>{t("channels")}</th>
                  <th>{t("urgentOnly")}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((s) => (
                  <tr key={s.id}>
                    <td>
                      {label(SUBSCRIPTION_TARGET, s.target, lang)}: <strong>{s.label ?? s.target_value}</strong>
                    </td>
                    <td>
                      {CHANNELS.map((c) => (
                        <label key={c} className="check small" style={{ display: "inline-flex", marginRight: 10 }}>
                          <input
                            type="checkbox"
                            checked={s.channels.includes(c)}
                            onChange={() => update.mutate({ id: s.id, channels: toggle(s.channels, c) })}
                          />
                          {label(CHANNEL, c, lang)}
                        </label>
                      ))}
                    </td>
                    <td>
                      <input
                        type="checkbox"
                        aria-label={t("urgentOnly")}
                        checked={s.urgent_only}
                        onChange={(e) => update.mutate({ id: s.id, urgent_only: e.target.checked })}
                      />
                    </td>
                    <td>
                      <button className="btn small danger" onClick={() => remove.mutate(s.id)}>
                        {t("delete")}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        }
      </Async>

      <h3 style={{ marginBottom: 0 }}>{t("addSubscription")}</h3>
      <form
        className="row"
        style={{ alignItems: "flex-end" }}
        onSubmit={(e) => {
          e.preventDefault();
          if (value.trim() && channels.length) add.mutate();
        }}
      >
        <label className="field">
          {t("target")}
          <select
            value={target}
            onChange={(e) => {
              setTarget(e.target.value as SubscriptionTarget);
              setValue("");
            }}
          >
            {Object.keys(SUBSCRIPTION_TARGET).map((k) => (
              <option key={k} value={k}>
                {label(SUBSCRIPTION_TARGET, k, lang)}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          {t("value")}
          {target === "atc_group" ? (
            <select value={value} onChange={(e) => setValue(e.target.value)} required>
              <option value="" />
              {atc.data?.map((g) => (
                <option key={g.code} value={g.code}>
                  {g.code} · {g.name}
                </option>
              ))}
            </select>
          ) : target === "disease" ? (
            <select value={value} onChange={(e) => setValue(e.target.value)} required>
              <option value="" />
              {diseases.data?.map((d) => (
                <option key={d.id} value={d.icd11_code}>
                  {d.icd11_code} · {d.name}
                </option>
              ))}
            </select>
          ) : (
            <input value={value} onChange={(e) => setValue(e.target.value)} required maxLength={200} />
          )}
        </label>
        <fieldset className="row" style={{ border: 0, padding: 0, margin: 0 }}>
          <legend className="visually-hidden">{t("channels")}</legend>
          {CHANNELS.map((c) => (
            <label key={c} className="check small">
              <input type="checkbox" checked={channels.includes(c)} onChange={() => setChannels((l) => toggle(l, c))} />
              {label(CHANNEL, c, lang)}
            </label>
          ))}
          <label className="check small">
            <input type="checkbox" checked={urgentOnly} onChange={(e) => setUrgentOnly(e.target.checked)} />
            {t("urgentOnly")}
          </label>
        </fieldset>
        <button className="btn primary" type="submit" disabled={add.isPending || !value.trim() || !channels.length}>
          {t("addSubscription")}
        </button>
      </form>
      {add.error ? <ErrorBox error={add.error} /> : null}
      {update.error ? <ErrorBox error={update.error} /> : null}
    </section>
  );
}

function Privacy() {
  const { t } = useApp();
  const qc = useQueryClient();
  const consents = useQuery({ queryKey: ["consents"], queryFn: () => api.consents() });
  const change = useMutation({
    mutationFn: ({ kind, on }: { kind: ConsentKind; on: boolean }) =>
      on ? api.grantConsent(kind) : api.revokeConsent(kind),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["consents"] });
      void qc.invalidateQueries({ queryKey: ["chat-sessions"] });
    },
  });
  return (
    <section className="card stack">
      <h2 style={{ margin: 0 }}>{t("privacy")}</h2>
      <p className="muted small" style={{ margin: 0 }}>
        {t("consentHint")}
      </p>
      <Async query={consents}>
        {(c) => (
          <div className="stack">
            {CONSENTS.map((kind) => (
              <label key={kind} className="check">
                <input
                  type="checkbox"
                  checked={c[kind]}
                  disabled={change.isPending}
                  onChange={(e) => change.mutate({ kind, on: e.target.checked })}
                />
                {t(`consent_${kind}`)}
              </label>
            ))}
          </div>
        )}
      </Async>
      {change.error ? <ErrorBox error={change.error} /> : null}
    </section>
  );
}
