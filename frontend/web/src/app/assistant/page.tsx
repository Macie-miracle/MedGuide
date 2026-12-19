import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { AssistantView } from "@/views/assistant";

export const metadata: Metadata = { title: "Assistant" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <AssistantView />
    </Suspense>
  );
}
