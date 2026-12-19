import { REVIEW_REASON, canReview, formatDateTime, label, type ReviewStatus } from "@mediguide/core";
import { useQuery } from "@tanstack/react-query";
import { Link } from "expo-router";
import { useState } from "react";
import { Pressable, Text } from "react-native";
import { Async, Badge, P, Row, Screen, Segmented, colors, styles } from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";

export default function ReviewList() {
  const { t, lang, user } = useApp();
  const [status, setStatus] = useState<ReviewStatus>("open");
  const q = useQuery({ queryKey: ["review", status], queryFn: () => api.reviewTasks(status), enabled: canReview(user) });
  if (!canReview(user)) return <Screen><P>{t("noAccess")}</P></Screen>;
  return (
    <Screen onRefresh={() => void q.refetch()} refreshing={q.isRefetching}>
      <Segmented
        label={t("status")}
        value={status}
        onChange={setStatus}
        options={[
          { value: "open", label: t("open") },
          { value: "approved", label: t("approved") },
          { value: "rejected", label: t("rejected") },
        ]}
      />
      <Async query={q}>
        {(rows) =>
          rows.length === 0 ? (
            <P muted>{t("empty")}</P>
          ) : (
            rows.map((r) => (
              <Link key={r.id} href={`/review/${r.id}`} asChild>
                <Pressable accessibilityRole="link" style={styles.card}>
                  <Text style={{ fontWeight: "700", color: colors.link }}>{r.title}</Text>
                  <Row>
                    {r.reasons.map((x) => (
                      <Badge key={x} tone={x === "sponsored" ? "sponsored" : "claim"}>
                        {label(REVIEW_REASON, x, lang)}
                      </Badge>
                    ))}
                  </Row>
                  <P muted small>
                    {r.proposed_by} · {formatDateTime(r.created_at, lang)}
                  </P>
                </Pressable>
              </Link>
            ))
          )
        }
      </Async>
    </Screen>
  );
}
