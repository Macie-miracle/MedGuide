import { Card, P, Screen } from "@/components/ui";
import { useApp } from "@/lib/app-context";

export default function Stock() {
  const { t } = useApp();
  return (
    <Screen>
      <Card>
        <P>{t("stockComingSoon")}</P>
      </Card>
    </Screen>
  );
}
