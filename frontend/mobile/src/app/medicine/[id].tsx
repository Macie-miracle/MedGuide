import {
  LEGAL_STATUS,
  POPULATION,
  STATEMENT_KIND,
  TECHNOLOGY,
  formatDate,
  label,
  severityRank,
  type MedicineDetail,
  type StatementKind,
} from "@mediguide/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, Stack, useLocalSearchParams } from "expo-router";
import { Text, View } from "react-native";
import {
  Async,
  Badge,
  Button,
  Card,
  Citation,
  H1,
  H2,
  P,
  Row,
  Screen,
  SeverityBadge,
  colors,
  styles,
} from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";

const ORDER: StatementKind[] = ["contraindication", "warning", "side_effect", "dosing_note", "storage"];

export default function MedicineScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { lang, mode } = useApp();
  const q = useQuery({ queryKey: ["medicine", id, lang, mode], queryFn: () => api.medicine(id, mode) });
  return (
    <Screen onRefresh={() => void q.refetch()} refreshing={q.isRefetching}>
      <Async query={q}>{(m) => <Body m={m} />}</Async>
    </Screen>
  );
}

function Body({ m }: { m: MedicineDetail }) {
  const { t, lang, user } = useApp();
  const src = (id: string) => m.sources.find((s) => s.id === id) ?? null;
  return (
    <View style={{ gap: 12 }}>
      <Stack.Screen options={{ title: m.generic_name }} />
      <H1>{m.generic_name}</H1>
      <Row>
        <Badge>{label(LEGAL_STATUS, m.legal_status, lang)}</Badge>
        <Badge>{label(TECHNOLOGY, m.technology_type, lang)}</Badge>
        {m.who_essential ? <Badge tone="fact">{t("whoEssential")}</Badge> : null}
      </Row>
      {m.last_verified_on ? (
        <P muted small>
          {t("verifiedOn", { date: formatDate(m.last_verified_on, lang) })} · {t("version", { n: m.version })}
        </P>
      ) : null}
      {m.public_note ? <Text style={styles.disclaimer}>{m.public_note}</Text> : null}
      {user && m.atc_codes[0] ? <Follow atc={m.atc_codes[0].slice(0, 1)} /> : null}

      <Card>
        <H2 style={{ marginTop: 0 }}>{t("overview")}</H2>
        {m.drug_class ? <Field term={t("drugClass")} value={m.drug_class} /> : null}
        {m.mechanism_of_action ? <Field term={t("mechanism")} value={m.mechanism_of_action} /> : null}
        {m.chemical_family ? <Field term={t("chemicalFamily")} value={m.chemical_family} /> : null}
        <P muted small>{t("atcCodes")}</P>
        {m.atc.map((a) => (
          <Row key={a.code}>
            {a.path.map((s, i) => (
              <Link key={s.code} href={`/atc/${s.code}`} style={{ color: colors.link }}>
                {i > 0 ? "› " : ""}
                {s.code}
              </Link>
            ))}
          </Row>
        ))}
      </Card>

      {m.indications.length > 0 ? (
        <Card>
          <H2 style={{ marginTop: 0 }}>{t("indications")}</H2>
          {m.indications.map((i) => (
            <View key={i.icd11_code} style={styles.statement}>
              <P>
                {i.disease ?? i.text} (ICD-11 {i.icd11_code})
              </P>
              <Citation source={src(i.source_id)} verifiedOn={i.verified_on} />
            </View>
          ))}
        </Card>
      ) : null}

      {m.products.length > 0 || m.brands.length > 0 ? (
        <Card>
          <H2 style={{ marginTop: 0 }}>{t("forms")}</H2>
          {m.products.map((p) => (
            <P key={`${p.dosage_form}${p.strength}${p.route}`}>
              • {p.strength} · {p.dosage_form.replace(/_/g, " ")} · {p.route}
            </P>
          ))}
          {m.brands.length > 0 ? <H2>{t("brands")}</H2> : null}
          {m.brands.map((b) => (
            <Row key={b.name}>
              <P>
                {b.name}
                {b.manufacturer ? ` (${b.manufacturer})` : ""}
              </P>
              {b.sponsored ? <Badge tone="sponsored">{t("sponsored")}</Badge> : null}
            </Row>
          ))}
        </Card>
      ) : null}

      {ORDER.filter((k) => m.statements[k]?.length).map((k) => (
        <Card key={k}>
          <H2 style={{ marginTop: 0 }}>{label(STATEMENT_KIND, k, lang)}</H2>
          {[...(m.statements[k] ?? [])]
            .sort((a, b) => severityRank(a.severity) - severityRank(b.severity))
            .map((s) => (
              <View key={s.text} style={styles.statement}>
                <SeverityBadge severity={s.severity} />
                <P>{s.text}</P>
                <Citation source={src(s.source_id)} verifiedOn={s.verified_on} />
              </View>
            ))}
        </Card>
      ))}

      {Object.keys(m.special_populations).length > 0 ? (
        <Card>
          <H2 style={{ marginTop: 0 }}>{t("specialPopulations")}</H2>
          {Object.entries(m.special_populations).map(([pop, items]) => (
            <View key={pop} style={{ gap: 4 }}>
              <Text style={{ fontWeight: "700" }}>{label(POPULATION, pop, lang)}</Text>
              {items?.map((s) => (
                <View key={s.text} style={styles.statement}>
                  <SeverityBadge severity={s.severity} />
                  <P>{s.text}</P>
                  <Citation source={src(s.source_id)} verifiedOn={s.verified_on} />
                </View>
              ))}
            </View>
          ))}
        </Card>
      ) : null}

      {m.interactions.length > 0 ? (
        <Card>
          <H2 style={{ marginTop: 0 }}>{t("interactions")}</H2>
          {[...m.interactions]
            .sort((a, b) => severityRank(a.severity) - severityRank(b.severity))
            .map((ix) => (
              <View key={ix.with.id} style={styles.statement}>
                <Row>
                  <Link href={`/medicine/${ix.with.id}`} style={{ color: colors.link, fontWeight: "700" }}>
                    {ix.with.generic_name}
                  </Link>
                  <SeverityBadge severity={ix.severity} />
                </Row>
                <P>{ix.effect}</P>
                {ix.management ? (
                  <P>
                    {t("management")}: {ix.management}
                  </P>
                ) : null}
                <Citation source={src(ix.source_id)} verifiedOn={ix.verified_on} />
              </View>
            ))}
        </Card>
      ) : null}

      <Card>
        <H2 style={{ marginTop: 0 }}>{t("sources")}</H2>
        {m.sources.map((s, i) => (
          <Text key={s.id} style={{ fontSize: 13 }}>
            {i + 1}. <Citation source={s} />
          </Text>
        ))}
      </Card>
    </View>
  );
}

function Field({ term, value }: { term: string; value: string }) {
  return (
    <View>
      <P muted small>{term}</P>
      <P>{value}</P>
    </View>
  );
}

function Follow({ atc }: { atc: string }) {
  const { t } = useApp();
  const qc = useQueryClient();
  const subs = useQuery({ queryKey: ["subscriptions"], queryFn: () => api.subscriptions() });
  const add = useMutation({
    mutationFn: () => api.subscribe({ target: "atc_group", target_value: atc, channels: ["in_app", "push"] }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["subscriptions"] }),
  });
  const on = subs.data?.some((s) => s.target === "atc_group" && s.target_value === atc);
  return (
    <Button
      title={on ? `✓ ${t("subscribed")}` : `${t("subscribe")} (ATC ${atc})`}
      disabled={on || add.isPending}
      onPress={() => add.mutate()}
    />
  );
}
