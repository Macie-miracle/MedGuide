import { LEGAL_STATUS, label, type MedicineSummary } from "@mediguide/core";
import { Link } from "expo-router";
import { Pressable, Text, View } from "react-native";
import { useApp } from "@/lib/app-context";
import { Badge, Row, colors, styles } from "./ui";

export function MedicineRow({ m, action }: { m: MedicineSummary; action?: React.ReactNode }) {
  const { t, lang } = useApp();
  return (
    <View style={styles.card}>
      <Link href={`/medicine/${m.id}`} asChild>
        <Pressable accessibilityRole="link">
          <Text style={{ fontWeight: "700", fontSize: 16, color: colors.link }}>{m.generic_name}</Text>
          <Text style={{ color: colors.text2, fontSize: 13 }}>
            {[m.drug_class, m.atc_codes.join(", ")].filter(Boolean).join(" · ")}
          </Text>
        </Pressable>
      </Link>
      <Row>
        <Badge>{label(LEGAL_STATUS, m.legal_status, lang)}</Badge>
        {m.who_essential ? <Badge tone="fact">{t("whoEssential")}</Badge> : null}
        {action}
      </Row>
    </View>
  );
}
