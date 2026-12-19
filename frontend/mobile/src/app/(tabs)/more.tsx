import { canReview, isAdmin, ROLE, label } from "@mediguide/core";
import { router } from "expo-router";
import { Button, Card, H2, NavRow, P, Screen, Segmented } from "@/components/ui";
import { useApp } from "@/lib/app-context";

export default function More() {
  const { t, lang, setLang, mode, setMode, canPro, user, signOut } = useApp();
  return (
    <Screen>
      <Card>
        <P muted small>{t("language")}</P>
        <Segmented
          label={t("language")}
          value={lang}
          onChange={setLang}
          options={[
            { value: "en", label: "English" },
            { value: "km", label: "ខ្មែរ" },
          ]}
        />
        <P muted small>{t("mode")}</P>
        {canPro ? (
          <Segmented
            label={t("mode")}
            value={mode}
            onChange={setMode}
            options={[
              { value: "professional", label: t("modeProfessional") },
              { value: "public", label: t("modePublic") },
            ]}
          />
        ) : (
          <P small>
            {t("modePublic")} · {t("modePublicHint")}
          </P>
        )}
        {user ? (
          <>
            <P small muted>
              {t("signedInAs", { email: user.email })} · {label(ROLE, user.role, lang)}
            </P>
            <Button title={t("signOut")} onPress={() => void signOut()} />
          </>
        ) : (
          <Button primary title={t("signIn")} onPress={() => router.push("/login")} />
        )}
      </Card>
      <NavRow href="/atc" title={t("navAtc")} />
      <NavRow href="/diseases" title={t("navDiseases")} />
      <NavRow href="/guides" title={t("navGuides")} />
      <NavRow href="/trends" title={t("navTrends")} />
      <NavRow href="/stock" title={t("navStock")} />
      <NavRow href="/settings" title={t("navSettings")} />
      {canReview(user) || isAdmin(user) ? <H2>Admin</H2> : null}
      {canReview(user) ? <NavRow href="/review" title={t("navReview")} /> : null}
      {isAdmin(user) ? <NavRow href="/sources" title={t("navSources")} /> : null}
    </Screen>
  );
}
