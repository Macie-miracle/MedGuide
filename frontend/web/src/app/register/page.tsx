import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { AuthView } from "@/views/auth";

export const metadata: Metadata = { title: "Create account" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <AuthView register />
    </Suspense>
  );
}
