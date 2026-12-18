import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { StockView } from "@/views/stock";

export const metadata: Metadata = { title: "Pharmacy stock" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <StockView />
    </Suspense>
  );
}
