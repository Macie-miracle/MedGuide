import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { HomeView } from "@/views/home";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <HomeView />
    </Suspense>
  );
}
