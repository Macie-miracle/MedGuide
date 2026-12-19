import { PATIENT_TYPE, TREATMENT_CATEGORY, TREATMENT_GOAL, label } from "@mediguide/core";
import { useQuery } from "@tanstack/react-query";
import { Stack, useLocalSearchParams } from "expo-router";
import { Text, View } from "react-native";
import { MedicineRow } from "@/components/medicine-row";
import { Async, Badge, Card, Citation, H1, H2, P, Row, Screen, styles } from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";

export default function DiseaseScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t, lang } = useApp();
  const q = useQuery({ queryKey: ["disease", id, lang], queryFn: () => api.disease(id) });
  return (
    <Screen>
      <Async query={q}>
        {(d) => {
          const src = (sid: string | null) => d.sources.find((s) => s.id === sid) ?? null;
          return (
            <View style={{ gap: 12 }}>
              <Stack.Screen options={{ title: d.name }} />
              <H1>{d.name}</H1>
              <P muted small>ICD-11 {d.icd11_code}</P>
              {d.overview ? (
                <Card>
                  <H2 style={{ marginTop: 0 }}>{t("overview")}</H2>
                  <P>{d.overview}</P>
                  {d.healing_stages ? (
                    <>
                      <Text style={{ fontWeight: "700" }}>{t("healingStages")}</Text>
                      <P>{d.healing_stages}</P>
                    </>
                  ) : null}
                  {d.recovery_factors ? (
                    <>
                      <Text style={{ fontWeight: "700" }}>{t("recoveryFactors")}</Text>
                      <P>{d.recovery_factors}</P>
                    </>
                  ) : null}
                </Card>
              ) : null}
              <Card>
                <H2 style={{ marginTop: 0 }}>{t("treatmentOptions")}</H2>
                {d.treatment_options.map((g) => (
                  <View key={g.goal} style={{ gap: 4 }}>
                    <Text style={{ fontWeight: "700" }}>{label(TREATMENT_GOAL, g.goal, lang)}</Text>
                    {g.options.map((o) => (
                      <View key={o.method} style={styles.statement}>
                        <P>
                          {label(TREATMENT_CATEGORY, o.category, lang)}
                          {o.notes ? ` · ${o.notes}` : ""}
                        </P>
                        <Citation source={src(o.source_id)} verifiedOn={o.verified_on} />
                      </View>
                    ))}
                  </View>
                ))}
              </Card>
              {d.medicine_classes.map((c) => (
                <View key={c.atc_code} style={{ gap: 6 }}>
                  <Row>
                    <H2 style={{ marginTop: 0 }}>
                      {c.atc_code} {c.name}
                    </H2>
                    {c.line ? <Badge>{c.line === "first" ? t("firstLine") : c.line === "second" ? t("secondLine") : c.line}</Badge> : null}
                  </Row>
                  {c.medicines.map((m) => (
                    <MedicineRow key={m.id} m={m} />
                  ))}
                </View>
              ))}
              {d.patient_guides.length > 0 ? (
                <Card>
                  <H2 style={{ marginTop: 0 }}>{t("patientGuides")}</H2>
                  {d.patient_guides.map((g) => (
                    <P key={g.id}>
                      • {label(PATIENT_TYPE, g.patient_type, lang)}: {g.title}
                    </P>
                  ))}
                </Card>
              ) : null}
              <Card>
                <H2 style={{ marginTop: 0 }}>{t("sources")}</H2>
                {d.sources.map((s) => (
                  <Citation key={s.id} source={s} />
                ))}
              </Card>
            </View>
          );
        }}
      </Async>
    </Screen>
  );
}
