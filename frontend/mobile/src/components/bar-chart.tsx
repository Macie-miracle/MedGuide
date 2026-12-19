import { useState } from "react";
import { Text, View } from "react-native";
import { useApp } from "@/lib/app-context";
import { Button, Card, H2, P, Row, colors } from "./ui";

export interface Bar {
  key: string;
  name: string;
  value: number;
  previous?: number;
}

/** One-series horizontal bars, largest first, value at the tip; a table view on request. */
export function BarChart({ title, bars }: { title: string; bars: Bar[] }) {
  const { t, lang } = useApp();
  const [table, setTable] = useState(false);
  const sorted = [...bars].sort((a, b) => b.value - a.value);
  const max = Math.max(1, ...sorted.map((b) => b.value));
  const fmt = new Intl.NumberFormat(lang === "km" ? "km-KH" : "en-GB");
  return (
    <Card>
      <Row style={{ justifyContent: "space-between" }}>
        <H2 style={{ marginTop: 0, fontSize: 16 }}>{title}</H2>
        <Button small title={table ? "Chart" : "Table"} onPress={() => setTable((v) => !v)} />
      </Row>
      {sorted.length === 0 ? <P muted>{t("empty")}</P> : null}
      {sorted.map((b) => {
        const a11y = `${b.name}: ${fmt.format(b.value)}${
          b.previous === undefined ? "" : ` (${t("previousPeriod")}: ${fmt.format(b.previous)})`
        }`;
        return table ? (
          <Row key={b.key} style={{ justifyContent: "space-between" }}>
            <P small style={{ flex: 1 }}>{b.name}</P>
            <P small>{fmt.format(b.value)}</P>
            <P small muted style={{ width: 60, textAlign: "right" }}>
              {b.previous === undefined ? "–" : fmt.format(b.previous)}
            </P>
          </Row>
        ) : (
          <View key={b.key} accessible accessibilityLabel={a11y} testID={`bar-${b.key}`} style={{ gap: 2 }}>
            <Text style={{ fontSize: 13, color: colors.text }}>{b.name}</Text>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
              <View
                style={{
                  height: 12,
                  width: `${(b.value / max) * 80}%`,
                  minWidth: 2,
                  backgroundColor: colors.series1,
                  borderTopRightRadius: 4,
                  borderBottomRightRadius: 4,
                }}
              />
              <Text style={{ fontSize: 13, color: colors.text }}>{fmt.format(b.value)}</Text>
            </View>
          </View>
        );
      })}
    </Card>
  );
}
