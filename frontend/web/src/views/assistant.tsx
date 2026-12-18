"use client";

import { formatDateTime, type AssistantAnswer, type Citation } from "@mediguide/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useApp } from "@/components/app-context";
import { ErrorBox } from "@/components/ui";
import { api } from "@/lib/api";

interface Message {
  role: "user" | "assistant";
  content: string;
  answer?: AssistantAnswer;
  citations?: Citation[] | null;
}

const HISTORY_TURNS = 6;

export function AssistantView() {
  const { t, lang, mode, user, meta } = useApp();
  const qc = useQueryClient();
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const consents = useQuery({
    queryKey: ["consents"],
    queryFn: () => api.consents(),
    enabled: !!user,
  });
  const saving = !!consents.data?.store_chat_history;

  const sessions = useQuery({
    queryKey: ["chat-sessions"],
    queryFn: () => api.chatSessions(),
    enabled: !!user && saving,
  });

  const toggleConsent = useMutation({
    mutationFn: (on: boolean) =>
      on ? api.grantConsent("store_chat_history") : api.revokeConsent("store_chat_history"),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["consents"] });
      void qc.invalidateQueries({ queryKey: ["chat-sessions"] });
    },
  });

  const ask = useMutation({
    mutationFn: (q: string) =>
      api.ask({
        question: q,
        mode,
        lang,
        session_id: sessionId,
        history: messages.slice(-HISTORY_TURNS * 2).map((m) => ({ role: m.role, content: m.content })),
      }),
    onSuccess: (answer) => {
      setMessages((prev) => [...prev, { role: "assistant", content: answer.answer, answer }]);
      if (answer.session_id) {
        setSessionId(answer.session_id);
        void qc.invalidateQueries({ queryKey: ["chat-sessions"] });
      }
    },
  });

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length]);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = question.trim();
    if (!q || ask.isPending) return;
    setMessages((prev) => [...prev, { role: "user", content: q }]);
    setQuestion("");
    ask.mutate(q);
  };

  const openSession = async (id: string) => {
    const s = await api.chatSession(id);
    setSessionId(s.id);
    setMessages(s.messages.map((m) => ({ role: m.role, content: m.content, citations: m.citations })));
  };

  const newChat = () => {
    setMessages([]);
    setSessionId(null);
  };

  return (
    <div className="stack">
      <div className="page-head">
        <h1>{t("navAssistant")}</h1>
        <button className="btn small" onClick={newChat}>
          {t("newChat")}
        </button>
      </div>
      <p className="muted" style={{ margin: 0 }}>
        {t("assistantIntro")} {mode === "public" ? t("assistantPublicIntro") : null}
      </p>

      {user ? (
        <label className="check card">
          <input
            type="checkbox"
            checked={saving}
            disabled={consents.isLoading || toggleConsent.isPending}
            onChange={(e) => toggleConsent.mutate(e.target.checked)}
          />
          <span>
            <strong>{t("saveChats")}</strong>
            <br />
            <span className="small muted">{t("saveChatsHint")}</span>
          </span>
        </label>
      ) : null}

      {saving && sessions.data && sessions.data.length > 0 ? (
        <details className="card">
          <summary>{t("history")}</summary>
          <ul>
            {sessions.data.map((s) => (
              <li key={s.id}>
                <button className="btn small" onClick={() => void openSession(s.id)}>
                  {s.title ?? "…"}
                </button>{" "}
                <span className="muted small">{formatDateTime(s.created_at, lang)}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      <div className="chat" aria-live="polite">
        {messages.map((m, i) => (
          <MessageBubble key={i} m={m} emergencyNumber={meta?.emergency_number ?? "119"} />
        ))}
        {ask.isPending ? <div className="msg assistant muted">{t("loading")}</div> : null}
        <div ref={endRef} />
      </div>
      {ask.error ? <ErrorBox error={ask.error} /> : null}

      <form className="chat-form" onSubmit={submit}>
        <input
          aria-label={t("askPlaceholder")}
          placeholder={t("askPlaceholder")}
          value={question}
          maxLength={2000}
          onChange={(e) => setQuestion(e.target.value)}
        />
        <button className="btn primary" type="submit" disabled={!question.trim() || ask.isPending}>
          {t("ask")}
        </button>
      </form>
    </div>
  );
}

function MessageBubble({ m, emergencyNumber }: { m: Message; emergencyNumber: string }) {
  const { t } = useApp();
  if (m.role === "user") return <div className="msg user">{m.content}</div>;
  const a = m.answer;
  const citations = a?.citations ?? m.citations ?? [];
  const emergency = !!a?.emergency;
  return (
    <div className={`msg assistant ${emergency ? "emergency" : ""}`}>
      {emergency ? (
        <p style={{ marginTop: 0, fontWeight: 700 }}>
          <a href={`tel:${a!.emergency!.number || emergencyNumber}`}>
            {t("emergencyCall", { number: a!.emergency!.number || emergencyNumber })}
          </a>
        </p>
      ) : null}
      <div>{m.content}</div>
      {a?.refusal ? (
        <p className="small" style={{ marginBottom: 0 }}>
          <span className="badge claim">{t(`refusal_${a.refusal}`)}</span>
        </p>
      ) : null}
      {a?.suggest_professional && !emergency ? (
        <p className="small muted" style={{ marginBottom: 0 }}>
          {t("suggestProfessional")}
        </p>
      ) : null}
      {citations.length > 0 ? (
        <ol className="small" style={{ marginBottom: 0, paddingLeft: 20 }}>
          {citations.map((c) => (
            <li key={c.n} value={c.n}>
              {c.app_link ? <Link href={c.app_link}>{c.title}</Link> : c.title}
              {c.sources.map((s) =>
                s.url ? (
                  <span key={s.url}>
                    {" · "}
                    <a href={s.url} target="_blank" rel="noopener noreferrer">
                      {s.publisher ?? s.title}
                    </a>
                  </span>
                ) : null,
              )}
            </li>
          ))}
        </ol>
      ) : null}
      {a?.stored ? <p className="small muted" style={{ marginBottom: 0 }}>{t("chatSaved")}</p> : null}
      {a ? <p className="small muted" style={{ marginBottom: 0 }}>{a.disclaimer}</p> : null}
    </div>
  );
}
