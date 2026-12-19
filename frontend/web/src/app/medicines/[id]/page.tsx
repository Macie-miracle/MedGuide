import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { MedicineView } from "@/views/medicine";

export const metadata: Metadata = { title: "Medicine" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <MedicineView />
    </Suspense>
  );
}
