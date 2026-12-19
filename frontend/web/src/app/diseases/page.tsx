import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { DiseasesView } from "@/views/diseases";

export const metadata: Metadata = { title: "Diseases and treatment" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <DiseasesView />
    </Suspense>
  );
}
