import { router } from "expo-router";
import { useState } from "react";
import { Button, Card, ErrorView, Input, P, Screen, Segmented } from "@/components/ui";
import { useApp } from "@/lib/app-context";

export default function Login() {
  const app = useApp();
  const { t } = app;
  const [kind, setKind] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      if (kind === "register") await app.register(email.trim(), password, name);
      else await app.signIn(email.trim(), password);
      if (router.canGoBack()) router.back();
      else router.replace("/");
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen>
      <Card>
        <Segmented
          label={t("signIn")}
          value={kind}
          onChange={setKind}
          options={[
            { value: "login", label: t("signIn") },
            { value: "register", label: t("register") },
          ]}
        />
        {kind === "register" ? (
          <Input accessibilityLabel={t("fullName")} placeholder={t("fullName")} value={name} onChangeText={setName} autoComplete="name" />
        ) : null}
        <Input
          accessibilityLabel={t("email")}
          placeholder={t("email")}
          value={email}
          onChangeText={setEmail}
          autoCapitalize="none"
          keyboardType="email-address"
          autoComplete="email"
        />
        <Input
          accessibilityLabel={t("password")}
          placeholder={t("password")}
          value={password}
          onChangeText={setPassword}
          secureTextEntry
          autoComplete={kind === "register" ? "new-password" : "current-password"}
        />
        {kind === "register" ? <P muted small>10+</P> : null}
        {error ? <ErrorView error={error} /> : null}
        <Button primary title={kind === "register" ? t("register") : t("signIn")} disabled={busy || !email || !password} onPress={() => void submit()} />
      </Card>
    </Screen>
  );
}
