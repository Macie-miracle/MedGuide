import { PATIENT_TYPE, label } from "@mediguide/core";
import { useQuery } from "@tanstack/react-query";
import { Async, Badge, Card, Citation, H2, P, Screen } from "@/components/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";

export default function Guides() {
  const { lang } = useApp();
  const q = useQuery({ queryKey: ["guides", lang], queryFn: () => api.patientGuides() });
  return (
    <Screen>
      <Async query={q}>
        {(rows) =>
          rows.map((g) => (
            <Card key={g.id}>
              <Badge>{label(PATIENT_TYPE, g.patient_type, lang)}</Badge>
              <H2 style={{ marginTop: 0 }}>{g.title}</H2>
              <P>{g.body}</P>
              <Citation source={g.source} verifiedOn={g.verified_on} />
            </Card>
          ))
        }
      </Async>
    </Screen>
  );
}
