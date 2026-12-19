import { formatDateTime, isAdmin, type SourceTestResult } from "@mediguide/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Switch, Text } from "react-native";
import { Async, Badge, Button, Card, ErrorView, ExternalLink, P, Row, Screen, colors } from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";

export default function Sources() {
  const { t, lang, user } = useApp();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["sources"], queryFn: () => api.sources(), enabled: isAdmin(user) });
  const [tests, setTests] = useState<Record<string, SourceTestResult>>({});
  const update = useMutation({
    mutationFn: (v: { id: string; enabled?: boolean; robots_checked?: boolean }) =>
      api.updateSource(v.id, { enabled: v.enabled, robots_checked: v.robots_checked }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sources"] }),
  });
  const test = useMutation({
    mutationFn: (id: string) => api.testSource(id),
    onSuccess: (r, id) => setTests((s) => ({ ...s, [id]: r })),
  });
  if (!isAdmin(user)) return <Screen><P>{t("noAccess")}</P></Screen>;
  return (
    <Screen onRefresh={() => void q.refetch()} refreshing={q.isRefetching}>
      {update.error ? <ErrorView error={update.error} /> : null}
      {test.error ? <ErrorView error={test.error} /> : null}
      <Async query={q}>
        {(rows) =>
          rows.map((s) => (
            <Card key={s.id}>
              <Text style={{ fontWeight: "700", fontSize: 16 }}>{s.name}</Text>
              <Row>
                <Badge>{s.kind.replace(/_/g, " ")}</Badge>
                <Badge tone={s.trust === "official" ? "fact" : s.trust === "marketing" ? "sponsored" : "default"}>{s.trust}</Badge>
                <Badge>{s.method}</Badge>
              </Row>
              <ExternalLink url={s.url}>{s.url}</ExternalLink>
              <Row style={{ justifyContent: "space-between" }}>
                <P small>{t("robotsChecked")}</P>
                <Switch value={s.robots_checked} onValueChange={(v) => update.mutate({ id: s.id, robots_checked: v })} />
              </Row>
              <Row style={{ justifyContent: "space-between" }}>
                <P small>{t("enabled")}</P>
                <Switch
                  value={s.enabled}
                  disabled={!s.robots_checked && !s.enabled}
                  onValueChange={(v) => update.mutate({ id: s.id, enabled: v })}
                />
              </Row>
              <P muted small>
                {t("lastFetched")}: {formatDateTime(s.last_fetched_at, lang) || "–"}
              </P>
              {s.last_error ? <P small style={{ color: colors.urgentFg }}>{t("lastError")}: {s.last_error}</P> : null}
              <Button small title={t("testFetch")} disabled={test.isPending} onPress={() => test.mutate(s.id)} />
              {tests[s.id] ? (
                <>
                  <Badge tone={tests[s.id].robots_allowed ? "fact" : "urgent"}>
                    {tests[s.id].robots_allowed ? t("robotsAllowed") : t("robotsBlocked")}
                  </Badge>
                  {tests[s.id].error ? <P small>{tests[s.id].error}</P> : null}
                  {tests[s.id].documents.map((d) => (
                    <P key={d.url} small>• {d.title ?? d.url}</P>
                  ))}
                </>
              ) : null}
            </Card>
          ))
        }
      </Async>
    </Screen>
  );
}
