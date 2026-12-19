import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { ReviewListView } from "@/views/admin";

export const metadata: Metadata = { title: "Review queue" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <ReviewListView />
    </Suspense>
  );
}
