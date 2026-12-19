import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { ReviewTaskView } from "@/views/admin";

export const metadata: Metadata = { title: "Review task" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <ReviewTaskView />
    </Suspense>
  );
}
