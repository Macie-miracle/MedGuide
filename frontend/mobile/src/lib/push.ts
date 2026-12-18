import Constants from "expo-constants";
import * as Device from "expo-device";
import * as Notifications from "expo-notifications";
import { AndroidImportance } from "expo-notifications";
import { Platform } from "react-native";
import { api } from "./api";

// Recalls arrive on the "alerts" channel at high priority; everything else on "digest".
// The backend picks the channel (backend/app/notify/senders.py).

if (Platform.OS !== "web") Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: true,
    shouldSetBadge: false,
  }),
});

export async function ensureAndroidChannels() {
  if (Platform.OS !== "android") return;
  await Notifications.setNotificationChannelAsync("alerts", {
    name: "Urgent alerts and recalls",
    importance: AndroidImportance.MAX,
  });
  await Notifications.setNotificationChannelAsync("digest", {
    name: "Medicine news",
    importance: AndroidImportance.DEFAULT,
  });
}

export type PushResult =
  | { ok: true; token: string }
  | { ok: false; reason: "simulator" | "denied" | "no_project" | "error"; detail?: string };

/** Ask for permission, get the Expo push token and register it with the backend. */
export async function registerForPush(): Promise<PushResult> {
  if (!Device.isDevice) return { ok: false, reason: "simulator" };
  await ensureAndroidChannels();
  let { status } = await Notifications.getPermissionsAsync();
  if (status !== "granted") ({ status } = await Notifications.requestPermissionsAsync());
  if (status !== "granted") return { ok: false, reason: "denied" };
  const projectId =
    (Constants.expoConfig?.extra as { eas?: { projectId?: string } } | undefined)?.eas?.projectId ||
    Constants.easConfig?.projectId;
  if (!projectId) return { ok: false, reason: "no_project" };
  try {
    const { data: token } = await Notifications.getExpoPushTokenAsync({ projectId });
    await api.registerDevice(token, Platform.OS === "ios" ? "ios" : "android");
    return { ok: true, token };
  } catch (e) {
    return { ok: false, reason: "error", detail: e instanceof Error ? e.message : String(e) };
  }
}

/** Where a tapped notification should open: the news item it is about. */
export function routeForNotification(data: Record<string, unknown> | undefined): string | null {
  const id = data?.news_item_id;
  return typeof id === "string" && /^[0-9a-f-]{36}$/i.test(id) ? `/news/${id}` : null;
}
