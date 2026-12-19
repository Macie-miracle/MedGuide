import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { TrendsView } from "@/views/trends";

export const metadata: Metadata = { title: "Trends" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <TrendsView />
    </Suspense>
  );
}
