import * as Notifications from "expo-notifications";
import { router, Stack } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { useEffect } from "react";
import { Platform } from "react-native";
import { colors } from "@/components/ui";
import { AppProviders, useApp } from "@/lib/app-context";
import { routeForNotification } from "@/lib/push";

void SplashScreen.preventAutoHideAsync();

function Navigator() {
  const { ready, t } = useApp();

  useEffect(() => {
    if (ready) void SplashScreen.hideAsync();
  }, [ready]);

  return (
    <>
    {Platform.OS !== "web" ? <OpenTappedNotification /> : null}
    <Stack
      screenOptions={{
        headerStyle: { backgroundColor: colors.surface },
        headerTintColor: colors.brand,
        headerTitleStyle: { color: colors.text },
        contentStyle: { backgroundColor: colors.bg },
      }}
    >
      <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
      <Stack.Screen name="medicine/[id]" options={{ title: "" }} />
      <Stack.Screen name="news/[id]" options={{ title: "" }} />
      <Stack.Screen name="atc/index" options={{ title: t("navAtc") }} />
      <Stack.Screen name="atc/[code]" options={{ title: "ATC" }} />
      <Stack.Screen name="diseases/index" options={{ title: t("navDiseases") }} />
      <Stack.Screen name="diseases/[id]" options={{ title: "" }} />
      <Stack.Screen name="guides" options={{ title: t("navGuides") }} />
      <Stack.Screen name="trends" options={{ title: t("navTrends") }} />
      <Stack.Screen name="stock" options={{ title: t("navStock") }} />
      <Stack.Screen name="settings" options={{ title: t("navSettings") }} />
      <Stack.Screen name="login" options={{ title: t("signIn"), presentation: "modal" }} />
      <Stack.Screen name="review/index" options={{ title: t("navReview") }} />
      <Stack.Screen name="review/[id]" options={{ title: t("navReview") }} />
      <Stack.Screen name="sources" options={{ title: t("navSources") }} />
    </Stack>
    </>
  );
}

/** Open the news item when the user taps an alert, also from a cold start (native only). */
function OpenTappedNotification() {
  const last = Notifications.useLastNotificationResponse();
  useEffect(() => {
    const href = routeForNotification(last?.notification.request.content.data);
    if (href) router.push(href as never);
  }, [last]);
  return null;
}

export default function RootLayout() {
  return (
    <AppProviders>
      <StatusBar style="dark" />
      <Navigator />
    </AppProviders>
  );
}
