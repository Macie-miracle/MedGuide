import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams } from "expo-router";
import { Async, NewsCard, Screen } from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";

/** Opened from a push notification or the in-app notification list. */
export default function NewsScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { lang, mode } = useApp();
  const q = useQuery({ queryKey: ["news", id, lang, mode], queryFn: () => api.digestItem(id, mode) });
  return (
    <Screen>
      <Async query={q}>{(item) => <NewsCard item={item} />}</Async>
    </Screen>
  );
}
