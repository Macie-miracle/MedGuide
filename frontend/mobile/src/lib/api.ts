import { createClient, type Lang, type TokenPair, type TokenStore } from "@mediguide/core";
import Constants from "expo-constants";
import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

// Tokens live in the device keychain / keystore, never in plain storage.
const TOKEN_KEY = "mediguide.tokens";

// The web build (a preview only; the real web app is frontend/web) has no keychain, so it
// keeps tokens in memory for the tab's lifetime.
let memory: TokenPair | null = null;
const memoryTokens: TokenStore = {
  async get() {
    return memory;
  },
  async set(tokens) {
    memory = tokens;
  },
};

const keychainTokens: TokenStore = {
  async get() {
    const raw = await SecureStore.getItemAsync(TOKEN_KEY);
    if (!raw) return null;
    try {
      return JSON.parse(raw) as TokenPair;
    } catch {
      return null;
    }
  },
  async set(tokens) {
    if (tokens) await SecureStore.setItemAsync(TOKEN_KEY, JSON.stringify(tokens));
    else await SecureStore.deleteItemAsync(TOKEN_KEY);
  },
};

export const secureTokens: TokenStore = Platform.OS === "web" ? memoryTokens : keychainTokens;

/** EXPO_PUBLIC_API_URL wins, then app.json "extra.apiUrl". Must end in /api/v1. */
export function apiUrl(): string {
  const fromEnv = process.env.EXPO_PUBLIC_API_URL;
  const fromConfig = (Constants.expoConfig?.extra as { apiUrl?: string } | undefined)?.apiUrl;
  return fromEnv || fromConfig || "http://localhost:8000/api/v1";
}

let currentLang: Lang = "en";
let authLost: () => void = () => {};

export function setApiLang(lang: Lang) {
  currentLang = lang;
}

export function onAuthLost(fn: () => void) {
  authLost = fn;
}

export const api = createClient({
  baseUrl: apiUrl(),
  tokens: secureTokens,
  lang: () => currentLang,
  onAuthLost: () => authLost(),
});
