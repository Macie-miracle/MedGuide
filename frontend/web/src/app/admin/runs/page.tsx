import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { RunsView } from "@/views/admin";

export const metadata: Metadata = { title: "Pipeline runs" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <RunsView />
    </Suspense>
  );
}
