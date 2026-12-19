import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { AtcIndexView } from "@/views/atc";

export const metadata: Metadata = { title: "ATC browser" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <AtcIndexView />
    </Suspense>
  );
}
