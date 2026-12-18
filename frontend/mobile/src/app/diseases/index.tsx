import { SCIENCE, TREATMENT_CATEGORY, label } from "@mediguide/core";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Async, Card, H2, Input, NavRow, P, Screen } from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";

export default function Diseases() {
  const { t, lang } = useApp();
  const [q, setQ] = useState("");
  const diseases = useQuery({ queryKey: ["diseases", lang, q], queryFn: () => api.diseases(q || undefined) });
  const methods = useQuery({ queryKey: ["methods", lang], queryFn: () => api.treatmentMethods() });
  const topics = useQuery({ queryKey: ["topics", lang], queryFn: () => api.referenceTopics() });
  return (
    <Screen>
      <Input accessibilityLabel={t("search")} placeholder={t("search")} value={q} onChangeText={setQ} />
      <Async query={diseases}>
        {(rows) =>
          rows.map((d) => <NavRow key={d.id} href={`/diseases/${d.id}`} title={d.name} subtitle={`ICD-11 ${d.icd11_code}`} />)
        }
      </Async>
      <H2>{t("treatmentMethods")}</H2>
      <Async query={methods}>
        {(rows) =>
          rows.map((m) => (
            <Card key={m.id}>
              <P style={{ fontWeight: "700" }}>{label(TREATMENT_CATEGORY, m.category, lang)}</P>
              {m.description ? <P small>{m.description}</P> : null}
            </Card>
          ))
        }
      </Async>
      <H2>{t("referenceSciences")}</H2>
      <Async query={topics}>
        {(rows) =>
          rows.map((r) => (
            <Card key={r.slug}>
              <P style={{ fontWeight: "700" }}>{r.title}</P>
              <P muted small>{label(SCIENCE, r.science, lang)}</P>
              <P small>{r.body}</P>
            </Card>
          ))
        }
      </Async>
    </Screen>
  );
}
