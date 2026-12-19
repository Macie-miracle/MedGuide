import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { GuidesView } from "@/views/diseases";

export const metadata: Metadata = { title: "Patient guides" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <GuidesView />
    </Suspense>
  );
}
