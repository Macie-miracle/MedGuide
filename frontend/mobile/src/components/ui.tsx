import {
  CONFIDENCE,
  EVENT_TYPE,
  SEVERITY,
  SEVERITY_COLORS,
  formatDate,
  hostOf,
  label,
  type NewsItem,
  type Severity,
  type SourceRef,
} from "@mediguide/core";
import { Link } from "expo-router";
import {
  ActivityIndicator,
  Linking,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  type TextInputProps,
  type TextStyle,
  type ViewStyle,
} from "react-native";
import { useApp } from "@/lib/app-context";

export const colors = {
  bg: "#f6f8fa",
  surface: "#ffffff",
  border: "#dde3ea",
  text: "#17212b",
  text2: "#55606d",
  brand: "#0b6e6e",
  brandSoft: "#e3f2f1",
  link: "#0a5c9e",
  urgentFg: "#8a1c1c",
  urgentBg: "#fde8e8",
  warnFg: "#854d0e",
  warnBg: "#fef9c3",
  sponsorFg: "#6b21a8",
  sponsorBg: "#f3e8ff",
  okFg: "#166534",
  okBg: "#dcfce7",
  series1: "#257de0",
};

/** Every screen: emergency number, disclaimer, then content. Pull to refresh when given. */
export function Screen({
  children,
  onRefresh,
  refreshing = false,
  scroll = true,
}: {
  children: React.ReactNode;
  onRefresh?: () => void;
  refreshing?: boolean;
  scroll?: boolean;
}) {
  const { t, meta, lang } = useApp();
  const n = meta?.emergency_number ?? "119";
  const header = (
    <>
      <Pressable
        accessibilityRole="link"
        onPress={() => void Linking.openURL(`tel:${n}`)}
        style={styles.emergency}
      >
        <Text style={styles.emergencyText}>{t("emergencyCall", { number: n })}</Text>
      </Pressable>
      <Text style={styles.disclaimer} accessibilityRole="text">
        {meta?.disclaimer?.[lang] ?? t("disclaimer")}
      </Text>
    </>
  );
  if (!scroll) {
    return (
      <View style={[styles.screen, { flex: 1 }]}>
        {header}
        {children}
      </View>
    );
  }
  return (
    <ScrollView
      style={styles.screen}
      contentContainerStyle={{ padding: 14, gap: 12, paddingBottom: 40 }}
      keyboardShouldPersistTaps="handled"
      refreshControl={
        onRefresh ? <RefreshControl refreshing={refreshing} onRefresh={onRefresh} /> : undefined
      }
    >
      {header}
      {children}
    </ScrollView>
  );
}

export function H1({ children }: { children: React.ReactNode }) {
  return (
    <Text style={styles.h1} accessibilityRole="header">
      {children}
    </Text>
  );
}

export function H2({ children, style }: { children: React.ReactNode; style?: TextStyle }) {
  return (
    <Text style={[styles.h2, style]} accessibilityRole="header">
      {children}
    </Text>
  );
}

export function P({
  children,
  muted,
  small,
  style,
}: {
  children: React.ReactNode;
  muted?: boolean;
  small?: boolean;
  style?: TextStyle;
}) {
  return (
    <Text style={[styles.p, muted && { color: colors.text2 }, small && { fontSize: 13 }, style]}>
      {children}
    </Text>
  );
}

export function Card({ children, style }: { children: React.ReactNode; style?: ViewStyle }) {
  return <View style={[styles.card, style]}>{children}</View>;
}

export function Row({ children, style }: { children: React.ReactNode; style?: ViewStyle }) {
  return <View style={[styles.row, style]}>{children}</View>;
}

type BadgeTone = "default" | "urgent" | "sponsored" | "fact" | "claim";
const TONES: Record<BadgeTone, { fg: string; bg: string }> = {
  default: { fg: colors.text, bg: "#eef1f4" },
  urgent: { fg: colors.urgentFg, bg: colors.urgentBg },
  sponsored: { fg: colors.sponsorFg, bg: colors.sponsorBg },
  fact: { fg: colors.okFg, bg: colors.okBg },
  claim: { fg: colors.warnFg, bg: colors.warnBg },
};

export function Badge({ children, tone = "default" }: { children: React.ReactNode; tone?: BadgeTone }) {
  const c = TONES[tone];
  return (
    <View style={[styles.badge, { backgroundColor: c.bg }]}>
      <Text style={[styles.badgeText, { color: c.fg }]}>{children}</Text>
    </View>
  );
}

export function SeverityBadge({ severity }: { severity: Severity | null | undefined }) {
  const { lang } = useApp();
  if (!severity) return null;
  const c = SEVERITY_COLORS[severity];
  return (
    <View style={[styles.badge, { backgroundColor: c.bg }]}>
      <Text style={[styles.badgeText, { color: c.fg }]}>{label(SEVERITY, severity, lang)}</Text>
    </View>
  );
}

export function Button({
  title,
  onPress,
  primary,
  danger,
  disabled,
  small,
}: {
  title: string;
  onPress: () => void;
  primary?: boolean;
  danger?: boolean;
  disabled?: boolean;
  small?: boolean;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [
        styles.btn,
        primary && { backgroundColor: colors.brand, borderColor: colors.brand },
        small && { paddingVertical: 5, paddingHorizontal: 10 },
        (disabled || pressed) && { opacity: disabled ? 0.5 : 0.8 },
      ]}
    >
      <Text
        style={[
          styles.btnText,
          primary && { color: "#fff" },
          danger && { color: colors.urgentFg },
          small && { fontSize: 13 },
        ]}
      >
        {title}
      </Text>
    </Pressable>
  );
}

export function Input(props: TextInputProps) {
  return <TextInput placeholderTextColor={colors.text2} {...props} style={[styles.input, props.style]} />;
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label: a11y,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
  label: string;
}) {
  return (
    <View style={styles.seg} accessibilityRole="radiogroup" accessibilityLabel={a11y}>
      {options.map((o) => {
        const on = o.value === value;
        return (
          <Pressable
            key={o.value}
            accessibilityRole="radio"
            accessibilityState={{ checked: on }}
            onPress={() => onChange(o.value)}
            style={[styles.segItem, on && { backgroundColor: colors.brand }]}
          >
            <Text style={{ color: on ? "#fff" : colors.text, fontSize: 14 }}>{o.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

export function Loading() {
  return <ActivityIndicator style={{ marginVertical: 20 }} color={colors.brand} />;
}

export function ErrorView({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useApp();
  return (
    <View style={styles.error} accessibilityRole="alert">
      <Text style={{ color: colors.urgentFg }}>{error instanceof Error ? error.message : t("error")}</Text>
      {onRetry ? <Button small title={t("retry")} onPress={onRetry} /> : null}
    </View>
  );
}

export function Async<T>({
  query,
  children,
}: {
  query: { data: T | undefined; isLoading: boolean; error: unknown; refetch: () => unknown };
  children: (data: T) => React.ReactNode;
}) {
  if (query.isLoading) return <Loading />;
  if (query.error) return <ErrorView error={query.error} onRetry={() => query.refetch()} />;
  if (query.data === undefined) return null;
  return <>{children(query.data)}</>;
}

export function ExternalLink({ url, children }: { url: string; children: React.ReactNode }) {
  return (
    <Text accessibilityRole="link" style={styles.link} onPress={() => void Linking.openURL(url)}>
      {children}
    </Text>
  );
}

export function Citation({ source, verifiedOn }: { source: SourceRef | null | undefined; verifiedOn?: string | null }) {
  const { t, lang } = useApp();
  return (
    <Text style={styles.cite}>
      {source?.url ? <ExternalLink url={source.url}>{source.title}</ExternalLink> : (source?.title ?? t("readSource"))}
      {verifiedOn ? ` · ${t("verifiedOn", { date: formatDate(verifiedOn, lang) })}` : ""}
    </Text>
  );
}

export function NewsCard({ item }: { item: NewsItem }) {
  const { t, lang } = useApp();
  return (
    <Card
      style={{
        ...(item.is_urgent ? { borderLeftWidth: 4, borderLeftColor: colors.urgentFg } : null),
        ...(item.is_sponsored ? { borderStyle: "dashed" as const, borderColor: colors.sponsorFg } : null),
      }}
    >
      <Row>
        <Badge tone={item.is_urgent ? "urgent" : "default"}>{label(EVENT_TYPE, item.event_type, lang)}</Badge>
        {item.is_sponsored ? <Badge tone="sponsored">{t("sponsored")}</Badge> : null}
        {item.claim_type ? (
          <Badge tone={item.claim_type === "regulatory_fact" ? "fact" : "claim"}>
            {item.claim_type === "regulatory_fact" ? t("regulatoryFact") : t("marketingClaim")}
          </Badge>
        ) : null}
        {item.confidence ? (
          <Badge>
            {t("confidence")}: {label(CONFIDENCE, item.confidence, lang)}
          </Badge>
        ) : null}
        {item.region ? <Badge>{item.region}</Badge> : null}
      </Row>
      {item.medicine_id ? (
        <Link href={`/medicine/${item.medicine_id}`} style={[styles.h3, styles.link]}>
          {item.headline}
        </Link>
      ) : (
        <Text style={styles.h3}>{item.headline}</Text>
      )}
      <P>{item.summary}</P>
      <Text style={styles.cite}>
        {item.event_date ? `${formatDate(item.event_date, lang)} · ` : ""}
        {t("sources")}:{" "}
        {item.sources.map((url, i) => (
          <Text key={url}>
            {i > 0 ? ", " : ""}
            <ExternalLink url={url}>{hostOf(url)}</ExternalLink>
          </Text>
        ))}
      </Text>
    </Card>
  );
}

export function NavRow({ href, title, subtitle }: { href: string; title: string; subtitle?: string }) {
  return (
    <Link href={href as never} asChild>
      <Pressable accessibilityRole="link" style={styles.card}>
        <Text style={{ fontWeight: "600", color: colors.text, fontSize: 16 }}>{title}</Text>
        {subtitle ? <Text style={{ color: colors.text2, fontSize: 13 }}>{subtitle}</Text> : null}
      </Pressable>
    </Link>
  );
}

export const styles = StyleSheet.create({
  screen: { backgroundColor: colors.bg },
  emergency: { backgroundColor: colors.urgentFg, borderRadius: 8, padding: 8 },
  emergencyText: { color: "#fff", textAlign: "center", fontWeight: "700" },
  disclaimer: {
    backgroundColor: colors.warnBg,
    color: colors.warnFg,
    borderRadius: 8,
    padding: 8,
    fontSize: 13,
  },
  h1: { fontSize: 24, fontWeight: "800", color: colors.text },
  h2: { fontSize: 18, fontWeight: "700", color: colors.text, marginTop: 6 },
  h3: { fontSize: 16, fontWeight: "700", color: colors.text },
  p: { fontSize: 15, lineHeight: 22, color: colors.text },
  card: {
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: 10,
    padding: 12,
    gap: 6,
  },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 6, alignItems: "center" },
  badge: { borderRadius: 999, paddingHorizontal: 8, paddingVertical: 2 },
  badgeText: { fontSize: 12, fontWeight: "600" },
  btn: {
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    borderRadius: 8,
    paddingVertical: 9,
    paddingHorizontal: 14,
    alignItems: "center",
  },
  btnText: { color: colors.text, fontSize: 15, fontWeight: "600" },
  input: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 9,
    backgroundColor: colors.surface,
    color: colors.text,
    fontSize: 15,
  },
  seg: {
    flexDirection: "row",
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 8,
    overflow: "hidden",
    alignSelf: "flex-start",
  },
  segItem: { paddingVertical: 6, paddingHorizontal: 12, backgroundColor: colors.surface },
  error: { backgroundColor: colors.urgentBg, borderRadius: 8, padding: 10, gap: 8 },
  link: { color: colors.link },
  cite: { fontSize: 12, color: colors.text2 },
  statement: { borderTopWidth: 1, borderTopColor: colors.border, paddingTop: 6, gap: 4 },
});
