import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { SourcesView } from "@/views/admin";

export const metadata: Metadata = { title: "Source manager" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <SourcesView />
    </Suspense>
  );
}
