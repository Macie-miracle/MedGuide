import { ALPHABET, type MedicineSummary } from "@mediguide/core";
import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";
import { MedicineRow } from "@/components/medicine-row";
import {
  Async,
  Button,
  Card,
  Citation,
  ErrorView,
  H2,
  Input,
  P,
  Row,
  Screen,
  SeverityBadge,
  colors,
  styles,
} from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";

export default function Search() {
  const { t, lang, canPro } = useApp();
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [letter, setLetter] = useState("");
  const [page, setPage] = useState(1);
  const [picked, setPicked] = useState<MedicineSummary[]>([]);
  const size = 20;

  const results = useQuery({
    queryKey: ["medicines", lang, q, letter, page],
    queryFn: () => api.medicines({ q: q || undefined, letter: letter || undefined, page, size }),
    placeholderData: keepPreviousData,
  });

  return (
    <Screen>
      <Row>
        <Input
          style={{ flex: 1 }}
          accessibilityLabel={t("search")}
          placeholder={t("searchPlaceholder")}
          value={text}
          onChangeText={setText}
          returnKeyType="search"
          onSubmitEditing={() => {
            setQ(text.trim());
            setLetter("");
            setPage(1);
          }}
        />
      </Row>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 4 }}>
        {["", ...ALPHABET].map((l) => {
          const on = letter === l;
          return (
            <Pressable
              key={l || "all"}
              accessibilityRole="button"
              accessibilityState={{ selected: on }}
              onPress={() => {
                setLetter(l);
                setQ("");
                setText("");
                setPage(1);
              }}
              style={{
                paddingHorizontal: 9,
                paddingVertical: 5,
                borderRadius: 6,
                borderWidth: 1,
                borderColor: on ? colors.brand : colors.border,
                backgroundColor: on ? colors.brand : colors.surface,
              }}
            >
              <Text style={{ color: on ? "#fff" : colors.text }}>{l || t("allLetters")}</Text>
            </Pressable>
          );
        })}
      </ScrollView>
      <Async query={results}>
        {(d) => (
          <View style={{ gap: 8 }}>
            <P muted small>{t("results", { count: d.total })}</P>
            {d.items.map((m) => (
              <MedicineRow
                key={m.id}
                m={m}
                action={
                  canPro && !picked.some((p) => p.id === m.id) ? (
                    <Button small title={`+ ${t("interactions")}`} onPress={() => setPicked((p) => [...p, m])} />
                  ) : null
                }
              />
            ))}
            {d.total > size ? (
              <Row>
                <Button small title="‹" disabled={page <= 1} onPress={() => setPage(page - 1)} />
                <P small muted>
                  {page} / {Math.ceil(d.total / size)}
                </P>
                <Button small title="›" disabled={page * size >= d.total} onPress={() => setPage(page + 1)} />
              </Row>
            ) : null}
          </View>
        )}
      </Async>
      {canPro && picked.length > 0 ? <Checker picked={picked} setPicked={setPicked} /> : null}
    </Screen>
  );
}

function Checker({
  picked,
  setPicked,
}: {
  picked: MedicineSummary[];
  setPicked: (fn: (p: MedicineSummary[]) => MedicineSummary[]) => void;
}) {
  const { t } = useApp();
  const check = useMutation({ mutationFn: (ids: string[]) => api.checkInteractions(ids) });
  return (
    <Card>
      <H2 style={{ marginTop: 0 }}>{t("checkInteractions")}</H2>
      <P muted small>{t("checkInteractionsHint")}</P>
      <Row>
        {picked.map((m) => (
          <Button
            key={m.id}
            small
            title={`${m.generic_name} ×`}
            onPress={() => setPicked((p) => p.filter((x) => x.id !== m.id))}
          />
        ))}
      </Row>
      <Button
        primary
        title={t("checkInteractions")}
        disabled={picked.length < 2 || check.isPending}
        onPress={() => check.mutate(picked.map((m) => m.id))}
      />
      {check.error ? <ErrorView error={check.error} /> : null}
      {check.data ? (
        <View style={{ gap: 6 }}>
          {check.data.interactions.length === 0 ? <P>{t("noInteractionsFound")}</P> : null}
          {check.data.interactions.map((ix) => (
            <View key={ix.medicines.join("+")} style={styles.statement}>
              <Row>
                <Text style={{ fontWeight: "700" }}>{ix.medicines.join(" + ")}</Text>
                <SeverityBadge severity={ix.severity} />
              </Row>
              <P>{ix.effect}</P>
              {ix.management ? (
                <P>
                  {t("management")}: {ix.management}
                </P>
              ) : null}
              <Citation source={ix.source} verifiedOn={ix.verified_on} />
            </View>
          ))}
          <P muted small>{check.data.note}</P>
        </View>
      ) : null}
    </Card>
  );
}
