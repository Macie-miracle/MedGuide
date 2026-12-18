import { EVENT_TYPE, formatDate, label } from "@mediguide/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "expo-router";
import { View } from "react-native";
import { Async, Badge, Button, Card, H1, H2, NewsCard, P, Row, Screen } from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";

export default function Home() {
  const { t, lang, mode, user } = useApp();
  const alerts = useQuery({ queryKey: ["alerts", lang, mode], queryFn: () => api.activeAlerts(mode) });
  const digest = useQuery({ queryKey: ["digest", lang, mode], queryFn: () => api.digest(mode) });
  const refresh = () => {
    void alerts.refetch();
    void digest.refetch();
  };
  return (
    <Screen onRefresh={refresh} refreshing={alerts.isRefetching || digest.isRefetching}>
      <H1>{t("urgentAlerts")}</H1>
      <Async query={alerts}>
        {(d) =>
          d.items.length === 0 ? <P muted>{t("noAlerts")}</P> : d.items.map((i) => <NewsCard key={i.id} item={i} />)
        }
      </Async>
      {user ? <Unread /> : null}
      <Row style={{ justifyContent: "space-between" }}>
        <H2>{t("todayDigest")}</H2>
        {digest.data ? <P muted small>{formatDate(digest.data.date, lang)}</P> : null}
      </Row>
      <Async query={digest}>
        {(d) =>
          d.count === 0 ? (
            <P muted>{t("noDigest")}</P>
          ) : (
            <View style={{ gap: 10 }}>
              {d.sections.map((s) => (
                <View key={s.event_type} style={{ gap: 8 }}>
                  <H2 style={{ fontSize: 16 }}>{label(EVENT_TYPE, s.event_type, lang)}</H2>
                  {s.items.map((i) => (
                    <NewsCard key={i.id} item={i} />
                  ))}
                </View>
              ))}
              {d.sponsored.length > 0 ? (
                <View style={{ gap: 8 }}>
                  <H2 style={{ fontSize: 16 }}>{t("sponsored")}</H2>
                  <P muted small>{t("sponsoredHint")}</P>
                  {d.sponsored.map((i) => (
                    <NewsCard key={i.id} item={i} />
                  ))}
                </View>
              ) : null}
            </View>
          )
        }
      </Async>
    </Screen>
  );
}

function Unread() {
  const { t, lang } = useApp();
  const qc = useQueryClient();
  const feed = useQuery({ queryKey: ["notifications", lang], queryFn: () => api.notifications(true, 10) });
  const read = useMutation({
    mutationFn: (id: string) => api.markRead(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });
  if (!feed.data || feed.data.items.length === 0) return null;
  return (
    <Card>
      <Row>
        <H2 style={{ marginTop: 0 }}>{t("notifications")}</H2>
        <Badge tone="urgent">{feed.data.unread}</Badge>
      </Row>
      {feed.data.items.map((n) => (
        <Row key={n.id} style={{ justifyContent: "space-between" }}>
          <Link href={`/news/${n.item.id}`} style={{ flex: 1, color: "#0a5c9e" }}>
            {n.item.headline}
          </Link>
          <Button small title={t("markRead")} onPress={() => read.mutate(n.id)} />
        </Row>
      ))}
    </Card>
  );
}
