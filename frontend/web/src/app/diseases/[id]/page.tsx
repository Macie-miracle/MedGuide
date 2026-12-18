import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { DiseaseView } from "@/views/diseases";

export const metadata: Metadata = { title: "Disease" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <DiseaseView />
    </Suspense>
  );
}
