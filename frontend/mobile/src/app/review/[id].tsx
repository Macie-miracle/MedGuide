import { CONFIDENCE, REVIEW_REASON, canReview, label, type Lang } from "@mediguide/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { Text, View } from "react-native";
import { Async, Badge, Button, Card, ErrorView, ExternalLink, H1, H2, Input, P, Row, Screen } from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";

const text = (v: unknown, lang: Lang) =>
  v && typeof v === "object" ? ((v as Record<string, string>)[lang] ?? (v as Record<string, string>).en ?? "") : v == null ? "" : String(v);

export default function ReviewTask() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t, lang, user } = useApp();
  const qc = useQueryClient();
  const [note, setNote] = useState("");
  const q = useQuery({ queryKey: ["review-task", id], queryFn: () => api.reviewTask(id), enabled: canReview(user) });
  const done = () => {
    void qc.invalidateQueries({ queryKey: ["review"] });
    router.back();
  };
  const approve = useMutation({ mutationFn: () => api.approveTask(id, note), onSuccess: done });
  const reject = useMutation({ mutationFn: () => api.rejectTask(id, note), onSuccess: done });
  if (!canReview(user)) return <Screen><P>{t("noAccess")}</P></Screen>;
  return (
    <Screen>
      <Async query={q}>
        {(task) => {
          const cur = task.current ?? {};
          return (
            <View style={{ gap: 12 }}>
              <H1>{task.title}</H1>
              <Row>
                {task.reasons.map((x) => (
                  <Badge key={x} tone={x === "sponsored" ? "sponsored" : "claim"}>
                    {label(REVIEW_REASON, x, lang)}
                  </Badge>
                ))}
                {cur.confidence ? (
                  <Badge>
                    {t("confidence")}: {label(CONFIDENCE, String(cur.confidence), lang)}
                  </Badge>
                ) : null}
              </Row>
              {task.verifier_notes ? (
                <Card>
                  <H2 style={{ marginTop: 0 }}>{t("verifierNotes")}</H2>
                  <P>{task.verifier_notes}</P>
                </Card>
              ) : null}
              {task.entity_type === "news_item" ? (
                <Card>
                  <P muted small>{t("summaryPro")}</P>
                  <P>{text(cur.summary_pro, lang)}</P>
                  <P muted small>{t("summaryPlain")}</P>
                  <P>{text(cur.summary_plain, lang)}</P>
                  {[cur.source_url, cur.second_source_url].filter(Boolean).map((u) => (
                    <ExternalLink key={String(u)} url={String(u)}>
                      {String(u)}
                    </ExternalLink>
                  ))}
                </Card>
              ) : null}
              {task.diff ? (
                <Card>
                  <H2 style={{ marginTop: 0 }}>{t("changes")}</H2>
                  {Object.entries(task.diff).map(([f, d]) => (
                    <View key={f}>
                      <Text style={{ fontWeight: "700" }}>{f}</Text>
                      <P small muted>{t("before")}: {JSON.stringify(d.before)}</P>
                      <P small>{t("after")}: {JSON.stringify(d.after)}</P>
                    </View>
                  ))}
                  <P muted small>{t("fourEyes")}</P>
                </Card>
              ) : null}
              {task.status === "open" ? (
                <Card>
                  <Input accessibilityLabel={t("note")} placeholder={t("note")} value={note} onChangeText={setNote} multiline />
                  <Row>
                    <Button primary title={t("approve")} disabled={approve.isPending || reject.isPending} onPress={() => approve.mutate()} />
                    <Button danger title={t("reject")} disabled={approve.isPending || reject.isPending} onPress={() => reject.mutate()} />
                  </Row>
                  {approve.error ? <ErrorView error={approve.error} /> : null}
                  {reject.error ? <ErrorView error={reject.error} /> : null}
                </Card>
              ) : (
                <Card>
                  <P>{t(task.status)}</P>
                  {task.decision_note ? <P muted>{task.decision_note}</P> : null}
                </Card>
              )}
            </View>
          );
        }}
      </Async>
    </Screen>
  );
}
