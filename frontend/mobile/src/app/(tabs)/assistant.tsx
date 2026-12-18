import type { AssistantAnswer, Citation as Cite } from "@mediguide/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "expo-router";
import { useRef, useState } from "react";
import {
  KeyboardAvoidingView,
  Linking,
  Platform,
  ScrollView,
  Switch,
  Text,
  View,
  type ScrollViewInstance,
} from "react-native";
import { Badge, Button, ErrorView, ExternalLink, Input, Loading, P, Row, Screen, colors } from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";

interface Message {
  role: "user" | "assistant";
  content: string;
  answer?: AssistantAnswer;
}

export default function Assistant() {
  const { t, lang, mode, user } = useApp();
  const qc = useQueryClient();
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const scroll = useRef<ScrollViewInstance>(null);

  const consents = useQuery({ queryKey: ["consents"], queryFn: () => api.consents(), enabled: !!user });
  const saving = !!consents.data?.store_chat_history;
  const toggle = useMutation({
    mutationFn: (on: boolean) =>
      on ? api.grantConsent("store_chat_history") : api.revokeConsent("store_chat_history"),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["consents"] }),
  });

  const ask = useMutation({
    mutationFn: (q: string) =>
      api.ask({
        question: q,
        mode,
        lang,
        session_id: sessionId,
        history: messages.slice(-12).map((m) => ({ role: m.role, content: m.content })),
      }),
    onSuccess: (a) => {
      setMessages((p) => [...p, { role: "assistant", content: a.answer, answer: a }]);
      if (a.session_id) setSessionId(a.session_id);
    },
  });

  const send = () => {
    const q = question.trim();
    if (!q || ask.isPending) return;
    setMessages((p) => [...p, { role: "user", content: q }]);
    setQuestion("");
    ask.mutate(q);
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <Screen scroll={false}>
        <ScrollView
          ref={scroll}
          style={{ flex: 1 }}
          contentContainerStyle={{ padding: 14, gap: 10 }}
          onContentSizeChange={() => scroll.current?.scrollToEnd({ animated: true })}
        >
          <P muted>
            {t("assistantIntro")} {mode === "public" ? t("assistantPublicIntro") : ""}
          </P>
          {user ? (
            <Row style={{ justifyContent: "space-between" }}>
              <View style={{ flex: 1 }}>
                <Text style={{ fontWeight: "600" }}>{t("saveChats")}</Text>
                <P muted small>{t("saveChatsHint")}</P>
              </View>
              <Switch
                accessibilityLabel={t("saveChats")}
                value={saving}
                disabled={toggle.isPending}
                onValueChange={(v) => toggle.mutate(v)}
              />
            </Row>
          ) : null}
          {messages.map((m, i) => (
            <Bubble key={i} m={m} />
          ))}
          {ask.isPending ? <Loading /> : null}
          {ask.error ? <ErrorView error={ask.error} /> : null}
          <Button small title={t("newChat")} onPress={() => (setMessages([]), setSessionId(null))} />
        </ScrollView>
        <Row style={{ padding: 10, borderTopWidth: 1, borderTopColor: colors.border, backgroundColor: colors.surface }}>
          <Input
            style={{ flex: 1 }}
            accessibilityLabel={t("askPlaceholder")}
            placeholder={t("askPlaceholder")}
            value={question}
            maxLength={2000}
            onChangeText={setQuestion}
            onSubmitEditing={send}
            returnKeyType="send"
          />
          <Button primary title={t("ask")} onPress={send} disabled={!question.trim() || ask.isPending} />
        </Row>
      </Screen>
    </KeyboardAvoidingView>
  );
}

function Bubble({ m }: { m: Message }) {
  const { t } = useApp();
  if (m.role === "user") {
    return (
      <View style={{ alignSelf: "flex-end", backgroundColor: colors.brand, borderRadius: 12, padding: 10, maxWidth: "85%" }}>
        <Text style={{ color: "#fff", fontSize: 15 }}>{m.content}</Text>
      </View>
    );
  }
  const a = m.answer;
  const emergency = a?.emergency;
  return (
    <View
      style={{
        alignSelf: "flex-start",
        maxWidth: "92%",
        borderRadius: 12,
        padding: 10,
        gap: 6,
        borderWidth: emergency ? 2 : 1,
        borderColor: emergency ? colors.urgentFg : colors.border,
        backgroundColor: emergency ? colors.urgentBg : colors.surface,
      }}
    >
      {emergency ? (
        <Button primary title={t("emergencyCall", { number: emergency.number })} onPress={() => void Linking.openURL(`tel:${emergency.number}`)} />
      ) : null}
      <P style={emergency ? { color: colors.urgentFg } : undefined}>{m.content}</P>
      {a?.refusal ? <Badge tone="claim">{t(`refusal_${a.refusal}`)}</Badge> : null}
      {a?.suggest_professional && !emergency ? <P muted small>{t("suggestProfessional")}</P> : null}
      {a?.citations.map((c: Cite) => (
        <Text key={c.n} style={{ fontSize: 13, color: colors.text2 }}>
          [{c.n}]{" "}
          {c.app_link?.startsWith("/medicines/") ? (
            <Link href={`/medicine/${c.app_link.split("/")[2]}`} style={{ color: colors.link }}>
              {c.title}
            </Link>
          ) : (
            c.title
          )}
          {c.sources.map((s) =>
            s.url ? (
              <Text key={s.url}>
                {" · "}
                <ExternalLink url={s.url}>{s.publisher ?? s.title}</ExternalLink>
              </Text>
            ) : null,
          )}
        </Text>
      ))}
      {a?.stored ? <P muted small>{t("chatSaved")}</P> : null}
      {a ? <P muted small>{a.disclaimer}</P> : null}
    </View>
  );
}
