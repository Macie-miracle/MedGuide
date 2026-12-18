import { Tabs } from "expo-router/js-tabs";
import { Text, type ColorValue } from "react-native";
import { colors } from "@/components/ui";
import { useApp } from "@/lib/app-context";

// Simple text glyphs keep the bundle free of icon fonts.
const icon = (glyph: string) =>
  function TabIcon({ color }: { color: ColorValue }) {
    return <Text style={{ color, fontSize: 18 }}>{glyph}</Text>;
  };

export default function TabsLayout() {
  const { t } = useApp();
  return (
    <Tabs
      screenOptions={{
        tabBarActiveTintColor: colors.brand,
        headerStyle: { backgroundColor: colors.surface },
        headerTitleStyle: { color: colors.text },
      }}
    >
      <Tabs.Screen name="index" options={{ title: t("navHome"), tabBarIcon: icon("⌂") }} />
      <Tabs.Screen name="search" options={{ title: t("navSearch"), tabBarIcon: icon("⌕") }} />
      <Tabs.Screen name="assistant" options={{ title: t("navAssistant"), tabBarIcon: icon("✦") }} />
      <Tabs.Screen name="more" options={{ title: t("more"), tabBarIcon: icon("☰") }} />
    </Tabs>
  );
}
