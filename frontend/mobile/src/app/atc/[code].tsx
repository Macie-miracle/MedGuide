import { useQuery } from "@tanstack/react-query";
import { Stack, useLocalSearchParams } from "expo-router";
import { MedicineRow } from "@/components/medicine-row";
import { Async, H1, H2, NavRow, P, Screen } from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";

export default function AtcNode() {
  const { code } = useLocalSearchParams<{ code: string }>();
  const { t, lang } = useApp();
  const node = useQuery({ queryKey: ["atc", lang, code], queryFn: () => api.atcNode(code) });
  const meds = useQuery({ queryKey: ["atc-meds", lang, code], queryFn: () => api.atcMedicines(code, 1, 100) });
  return (
    <Screen>
      <Stack.Screen options={{ title: code }} />
      <Async query={node}>
        {(n) => (
          <>
            <P muted small>{n.path.map((p) => p.code).join(" › ")}</P>
            <H1>
              {n.code} · {n.name}
            </H1>
            {n.children.map((c) => (
              <NavRow
                key={c.code}
                href={`/atc/${c.code}`}
                title={`${c.code} · ${c.name}`}
                subtitle={t("medicinesCount", { count: c.medicine_count })}
              />
            ))}
          </>
        )}
      </Async>
      <H2>{t("medicinesInGroup")}</H2>
      <Async query={meds}>
        {(d) => (d.items.length === 0 ? <P muted>{t("empty")}</P> : d.items.map((m) => <MedicineRow key={m.id} m={m} />))}
      </Async>
    </Screen>
  );
}
