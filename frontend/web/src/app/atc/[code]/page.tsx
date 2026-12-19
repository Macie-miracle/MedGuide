import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { AtcNodeView } from "@/views/atc";

export const metadata: Metadata = { title: "ATC group" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <AtcNodeView />
    </Suspense>
  );
}
