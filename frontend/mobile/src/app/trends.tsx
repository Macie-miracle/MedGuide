import { EVENT_TYPE, formatDate, label } from "@mediguide/core";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { View } from "react-native";
import { BarChart } from "@/components/bar-chart";
import { Async, Card, P, Row, Screen, Segmented } from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";

const delta = (a: number, b: number) => (a - b === 0 ? "±0" : a - b > 0 ? `+${a - b}` : `${a - b}`);

export default function Trends() {
  const { t, lang, mode } = useApp();
  const [period, setPeriod] = useState<"week" | "month">("week");
  const atc = useQuery({ queryKey: ["atc", lang], queryFn: () => api.atcGroups() });
  const q = useQuery({ queryKey: ["trends", lang, mode, period], queryFn: () => api.trends(period, mode) });
  const atcName = (c: string) => atc.data?.find((g) => g.code === c)?.name ?? c;
  return (
    <Screen>
      <Segmented
        label={t("trends")}
        value={period}
        onChange={setPeriod}
        options={[
          { value: "week", label: t("week") },
          { value: "month", label: t("month") },
        ]}
      />
      <Async query={q}>
        {(r) => {
          if (!r) return <P muted>{t("noTrends")}</P>;
          const m = r.metrics;
          return (
            <View style={{ gap: 12 }}>
              <P muted small>
                {formatDate(r.period_start, lang)} · {r.narrative}
              </P>
              {!m ? (
                <P muted>{t("trendsProOnly")}</P>
              ) : (
                <>
                  <Row>
                    <Card style={{ flex: 1 }}>
                      <P muted small>{t("totalEvents")}</P>
                      <P style={{ fontSize: 28, fontWeight: "800" }}>{m.total}</P>
                      <P muted small>{t("vsPrevious", { delta: delta(m.total, m.previous.total) })}</P>
                    </Card>
                    <Card style={{ flex: 1 }}>
                      <P muted small>{t("urgentEvents")}</P>
                      <P style={{ fontSize: 28, fontWeight: "800" }}>{m.urgent}</P>
                      <P muted small>{t("vsPrevious", { delta: delta(m.urgent, m.previous.urgent) })}</P>
                    </Card>
                  </Row>
                  <BarChart
                    title={t("byAtcGroup")}
                    bars={Object.entries(m.by_atc_group).map(([k, v]) => ({
                      key: k,
                      name: `${k} · ${atcName(k)}`,
                      value: v,
                      previous: m.previous.by_atc_group[k] ?? 0,
                    }))}
                  />
                  <BarChart
                    title={t("byEventType")}
                    bars={Object.entries(m.by_event_type).map(([k, v]) => ({
                      key: k,
                      name: label(EVENT_TYPE, k, lang),
                      value: v,
                      previous: m.previous.by_event_type[k] ?? 0,
                    }))}
                  />
                  <BarChart
                    title={t("topMedicines")}
                    bars={Object.entries(m.top_medicines).map(([k, v]) => ({
                      key: k,
                      name: k,
                      value: v,
                      previous: m.previous.top_medicines[k] ?? 0,
                    }))}
                  />
                </>
              )}
            </View>
          );
        }}
      </Async>
    </Screen>
  );
}
