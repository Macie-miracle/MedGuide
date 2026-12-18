"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useApp } from "@/components/app-context";
import { ErrorBox } from "@/components/ui";

export function AuthView({ register = false }: { register?: boolean }) {
  const app = useApp();
  const { t } = app;
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (register) await app.register(email, password, name);
      else await app.signIn(email, password);
      router.push("/");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="card stack" style={{ maxWidth: 420 }} onSubmit={submit}>
      <h1 style={{ margin: 0 }}>{register ? t("register") : t("signIn")}</h1>
      {register ? (
        <label className="field">
          {t("fullName")}
          <input value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" />
        </label>
      ) : null}
      <label className="field">
        {t("email")}
        <input
          type="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          autoComplete="email"
        />
      </label>
      <label className="field">
        {t("password")}
        <input
          type="password"
          required
          minLength={register ? 10 : undefined}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete={register ? "new-password" : "current-password"}
        />
      </label>
      {error ? <ErrorBox error={error} /> : null}
      <button className="btn primary" type="submit" disabled={busy}>
        {register ? t("register") : t("signIn")}
      </button>
      <p className="small" style={{ margin: 0 }}>
        {register ? (
          <Link href="/login">{t("signIn")}</Link>
        ) : (
          <Link href="/register">{t("register")}</Link>
        )}
      </p>
    </form>
  );
}
