import { useQuery } from "@tanstack/react-query";
import { Async, NavRow, Screen } from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";

export default function AtcIndex() {
  const { t, lang } = useApp();
  const q = useQuery({ queryKey: ["atc", lang], queryFn: () => api.atcGroups() });
  return (
    <Screen>
      <Async query={q}>
        {(rows) =>
          rows.map((g) => (
            <NavRow
              key={g.code}
              href={`/atc/${g.code}`}
              title={`${g.code} · ${g.name}`}
              subtitle={t("medicinesCount", { count: g.medicine_count })}
            />
          ))
        }
      </Async>
    </Screen>
  );
}
