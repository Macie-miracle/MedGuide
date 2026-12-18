import {
  CHANNEL,
  SUBSCRIPTION_TARGET,
  label,
  type Channel,
  type ConsentKind,
  type SubscriptionTarget,
} from "@mediguide/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { router } from "expo-router";
import { useState } from "react";
import { Switch, Text, View } from "react-native";
import { Async, Button, Card, ErrorView, H2, Input, P, Row, Screen, Segmented, styles } from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";
import { registerForPush, type PushResult } from "@/lib/push";

const CHANNELS: Channel[] = ["in_app", "push", "email"];
const CONSENTS: ConsentKind[] = ["store_chat_history", "health_data", "marketing_email"];

export default function Settings() {
  const { t, user } = useApp();
  if (!user) {
    return (
      <Screen>
        <Card>
          <P>{t("signInNeeded")}</P>
          <Button primary title={t("signIn")} onPress={() => router.push("/login")} />
        </Card>
      </Screen>
    );
  }
  return (
    <Screen>
      <Push />
      <Subscriptions />
      <Privacy />
    </Screen>
  );
}

function Push() {
  const { t } = useApp();
  const [result, setResult] = useState<PushResult | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Card>
      <H2 style={{ marginTop: 0 }}>{t("notifications")}</H2>
      <P>{result?.ok ? t("pushOn") : t("pushOff")}</P>
      {result && !result.ok ? <P muted small>{result.reason}{result.detail ? `: ${result.detail}` : ""}</P> : null}
      <Button
        primary
        title={t("enablePush")}
        disabled={busy || result?.ok}
        onPress={async () => {
          setBusy(true);
          setResult(await registerForPush());
          setBusy(false);
        }}
      />
    </Card>
  );
}

function Subscriptions() {
  const { t, lang } = useApp();
  const qc = useQueryClient();
  const subs = useQuery({ queryKey: ["subscriptions"], queryFn: () => api.subscriptions() });
  const [target, setTarget] = useState<SubscriptionTarget>("atc_group");
  const [value, setValue] = useState("");
  const refresh = () => qc.invalidateQueries({ queryKey: ["subscriptions"] });
  const add = useMutation({
    mutationFn: () => api.subscribe({ target, target_value: value.trim(), channels: ["in_app", "push"] }),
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
  const toggle = (l: Channel[], c: Channel) => (l.includes(c) ? l.filter((x) => x !== c) : [...l, c]);

  return (
    <Card>
      <H2 style={{ marginTop: 0 }}>{t("alertSubscriptions")}</H2>
      <Async query={subs}>
        {(rows) =>
          rows.length === 0 ? (
            <P muted>{t("empty")}</P>
          ) : (
            rows.map((s) => (
              <View key={s.id} style={styles.statement}>
                <Text style={{ fontWeight: "700" }}>
                  {label(SUBSCRIPTION_TARGET, s.target, lang)}: {s.label ?? s.target_value}
                </Text>
                <Row>
                  {CHANNELS.map((c) => (
                    <Button
                      key={c}
                      small
                      primary={s.channels.includes(c)}
                      title={label(CHANNEL, c, lang)}
                      onPress={() => update.mutate({ id: s.id, channels: toggle(s.channels, c) })}
                    />
                  ))}
                </Row>
                <Row style={{ justifyContent: "space-between" }}>
                  <Row>
                    <Switch
                      accessibilityLabel={t("urgentOnly")}
                      value={s.urgent_only}
                      onValueChange={(v) => update.mutate({ id: s.id, urgent_only: v })}
                    />
                    <P small>{t("urgentOnly")}</P>
                  </Row>
                  <Button small danger title={t("delete")} onPress={() => remove.mutate(s.id)} />
                </Row>
              </View>
            ))
          )
        }
      </Async>
      <H2>{t("addSubscription")}</H2>
      <Segmented
        label={t("target")}
        value={target}
        onChange={setTarget}
        options={(["atc_group", "disease", "brand"] as SubscriptionTarget[]).map((v) => ({
          value: v,
          label: label(SUBSCRIPTION_TARGET, v, lang),
        }))}
      />
      <Input
        accessibilityLabel={t("value")}
        placeholder={target === "atc_group" ? "C, A10…" : target === "disease" ? "5A11" : "Glucophage"}
        value={value}
        onChangeText={setValue}
        autoCapitalize={target === "brand" ? "words" : "characters"}
      />
      <Button primary title={t("addSubscription")} disabled={!value.trim() || add.isPending} onPress={() => add.mutate()} />
      {add.error ? <ErrorView error={add.error} /> : null}
      {update.error ? <ErrorView error={update.error} /> : null}
    </Card>
  );
}

function Privacy() {
  const { t } = useApp();
  const qc = useQueryClient();
  const consents = useQuery({ queryKey: ["consents"], queryFn: () => api.consents() });
  const change = useMutation({
    mutationFn: ({ kind, on }: { kind: ConsentKind; on: boolean }) =>
      on ? api.grantConsent(kind) : api.revokeConsent(kind),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["consents"] }),
  });
  return (
    <Card>
      <H2 style={{ marginTop: 0 }}>{t("privacy")}</H2>
      <P muted small>{t("consentHint")}</P>
      <Async query={consents}>
        {(c) =>
          CONSENTS.map((k) => (
            <Row key={k} style={{ justifyContent: "space-between" }}>
              <P style={{ flex: 1 }}>{t(`consent_${k}`)}</P>
              <Switch
                accessibilityLabel={t(`consent_${k}`)}
                value={c[k]}
                disabled={change.isPending}
                onValueChange={(on) => change.mutate({ kind: k, on })}
              />
            </Row>
          ))
        }
      </Async>
      {change.error ? <ErrorView error={change.error} /> : null}
    </Card>
  );
}
