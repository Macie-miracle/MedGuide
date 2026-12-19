import {
  formatDate,
  isIsoDate,
  productName,
  type MessageKey,
  type ProductLabel,
  type StockFlag,
  type StockRow,
} from "@mediguide/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { router } from "expo-router";
import { useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";
import { Async, Button, Card, ErrorView, H2, Input, P, Row, Screen, Segmented, colors, styles } from "@/components/ui";
import { api } from "@/lib/api";
import { FlagBadge } from "@/components/stock-flag";
import { useApp } from "@/lib/app-context";

const FLAGS: StockFlag[] = ["recall", "expired", "near_expiry", "low_stock"];

export default function Stock() {
  const { t, user } = useApp();
  const list = useQuery({ queryKey: ["pharmacies"], queryFn: () => api.pharmacies(), enabled: !!user });
  const [chosen, setChosen] = useState<string | null>(null);
  if (!user) {
    return (
      <Screen>
        <Card>
          <P>{t("signInNeeded")}</P>
          <Button primary title={t("signIn")} onPress={() => router.push("/login")} />
        </Card>
      </Screen>
    );
  }
  return (
    <Screen>
      <Async query={list}>
        {(items) => {
          if (items.length === 0)
            return (
              <Card>
                <P>{t("noPharmacy")}</P>
              </Card>
            );
          const current = items.find((p) => p.id === chosen) ?? items[0];
          return (
            <>
              {items.length > 1 ? (
                <Segmented
                  label={t("pharmacy")}
                  value={current.id}
                  onChange={setChosen}
                  options={items.map((p) => ({ value: p.id, label: p.name }))}
                />
              ) : null}
              <PharmacyStock key={current.id} pharmacyId={current.id} name={current.name} />
            </>
          );
        }}
      </Async>
    </Screen>
  );
}

function PharmacyStock({ pharmacyId, name }: { pharmacyId: string; name: string }) {
  const { t, lang } = useApp();
  const qc = useQueryClient();
  const [flag, setFlag] = useState<StockFlag | "all">("all");
  const stock = useQuery({ queryKey: ["stock", pharmacyId, lang], queryFn: () => api.stock(pharmacyId) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["stock", pharmacyId] });
  const writeOff = useMutation({ mutationFn: () => api.writeOffExpired(pharmacyId), onSuccess: refresh });
  return (
    <Async query={stock}>
      {(report) => {
        const rows = flag === "all" ? report.items : report.items.filter((r) => r.flags.includes(flag));
        return (
          <>
            <Card>
              <H2 style={{ marginTop: 0 }}>{name}</H2>
              <P muted small>
                {t("asOf", { date: formatDate(report.as_of, lang) })}
              </P>
              <P muted small>
                {t("stockIntro")}
              </P>
              <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                <Segmented
                  label={t("navStock")}
                  value={flag}
                  onChange={setFlag}
                  options={[
                    { value: "all", label: t("allItems") },
                    ...FLAGS.map((f) => ({ value: f, label: `${t(`flag_${f}` as MessageKey)} ${report.counts[f]}` })),
                  ]}
                />
              </ScrollView>
              {report.counts.expired > 0 ? (
                <View style={{ marginTop: 10 }}>
                  <Button
                    danger
                    small
                    title={t("writeOffExpired")}
                    disabled={writeOff.isPending}
                    onPress={() => writeOff.mutate()}
                  />
                </View>
              ) : null}
              {writeOff.data ? <P small>{t("writtenOff", { units: writeOff.data.units })}</P> : null}
              {writeOff.error ? <ErrorView error={writeOff.error} /> : null}
            </Card>
            <Receive pharmacyId={pharmacyId} onDone={refresh} />
            {rows.length === 0 ? (
              <Card>
                <P muted>{t("noStock")}</P>
              </Card>
            ) : (
              rows.map((r) => <StockCard key={r.product_id} row={r} pharmacyId={pharmacyId} onDone={refresh} />)
            )}
          </>
        );
      }}
    </Async>
  );
}

function StockCard({ row, pharmacyId, onDone }: { row: StockRow; pharmacyId: string; onDone: () => void }) {
  const { t, lang } = useApp();
  const [open, setOpen] = useState(false);
  const [qty, setQty] = useState("1");
  const dispense = useMutation({
    mutationFn: () => api.dispense(pharmacyId, row.product_id, Number(qty)),
    onSuccess: onDone,
  });
  return (
    <Card>
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ expanded: open }}
        accessibilityLabel={`${productName(row)}, ${t("onHand")} ${row.on_hand}`}
        onPress={() => setOpen((o) => !o)}
        testID={`stock-${row.product_id}`}
      >
        <Text style={styles.h3}>{productName(row)}</Text>
        <Row style={{ marginTop: 4 }}>
          <Text style={{ color: colors.text }}>
            {t("onHand")}: <Text style={{ fontWeight: "700" }}>{row.on_hand}</Text>
          </Text>
          {row.next_expiry ? (
            <Text style={{ color: colors.text2 }}>
              {t("nextExpiry")}: {formatDate(row.next_expiry, lang)}
            </Text>
          ) : null}
        </Row>
        {row.flags.length ? (
          <Row style={{ marginTop: 6 }}>
            {row.flags.map((f) => (
              <FlagBadge key={f} flag={f} />
            ))}
          </Row>
        ) : null}
      </Pressable>
      {open ? (
        <View style={{ marginTop: 10, gap: 8 }}>
          {row.recalls.map((r) => (
            <Pressable key={r.news_item_id} onPress={() => router.push(`/news/${r.news_item_id}`)}>
              <Text style={{ color: colors.urgentFg }}>⚠ {r.headline ?? r.brand_name}</Text>
            </Pressable>
          ))}
          {row.batches.map((b) => (
            <Row key={b.id} style={{ justifyContent: "space-between" }}>
              <Text style={{ color: colors.text }}>
                {b.batch_no} · {formatDate(b.expiry_date, lang)}
                {b.days_to_expiry >= 0 ? ` · ${t("daysLeft", { days: b.days_to_expiry })}` : ""}
              </Text>
              <Text style={{ color: colors.text, fontWeight: "700" }}>{b.quantity}</Text>
            </Row>
          ))}
          <Row>
            <Input
              keyboardType="number-pad"
              accessibilityLabel={t("quantity")}
              value={qty}
              onChangeText={setQty}
              style={{ width: 90 }}
            />
            <Button
              primary
              title={t("dispense")}
              disabled={dispense.isPending || !(Number(qty) > 0) || row.on_hand === 0}
              onPress={() => dispense.mutate()}
            />
          </Row>
          {dispense.data ? (
            <P small>
              {t("dispensedFrom", {
                qty: dispense.data.dispensed,
                batches: dispense.data.from_batches.map((b) => `${b.batch_no} × ${b.quantity}`).join(", "),
              })}
            </P>
          ) : null}
          {dispense.error ? <ErrorView error={dispense.error} /> : null}
        </View>
      ) : null}
    </Card>
  );
}

function Receive({ pharmacyId, onDone }: { pharmacyId: string; onDone: () => void }) {
  const { t } = useApp();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [product, setProduct] = useState<ProductLabel | null>(null);
  const [batchNo, setBatchNo] = useState("");
  const [expiry, setExpiry] = useState("");
  const [qty, setQty] = useState("");
  const results = useQuery({
    queryKey: ["products", q],
    queryFn: () => api.products(q),
    enabled: open && q.trim().length >= 2 && !product,
  });
  const receive = useMutation({
    mutationFn: () =>
      api.receive(pharmacyId, {
        product_id: product!.product_id,
        batch_no: batchNo.trim(),
        expiry_date: expiry,
        quantity: Number(qty),
      }),
    onSuccess: () => {
      setBatchNo("");
      setExpiry("");
      setQty("");
      onDone();
    },
  });
  const ready = !!product && batchNo.trim() && isIsoDate(expiry) && Number(qty) > 0;
  if (!open) {
    return <Button title={t("receiveStock")} onPress={() => setOpen(true)} />;
  }
  return (
    <Card>
      <H2 style={{ marginTop: 0 }}>{t("receiveStock")}</H2>
      <Input
        placeholder={t("chooseProduct")}
        value={product ? productName(product) : q}
        onChangeText={(v) => {
          setProduct(null);
          setQ(v);
        }}
      />
      {!product
        ? (results.data ?? []).map((p) => (
            <Pressable key={p.product_id} onPress={() => setProduct(p)} style={{ paddingVertical: 8 }}>
              <Text style={{ color: colors.link }}>{productName(p)}</Text>
            </Pressable>
          ))
        : null}
      <Input placeholder={t("batchNo")} value={batchNo} onChangeText={setBatchNo} autoCapitalize="characters" />
      <Input placeholder={`${t("expiryDate")} (YYYY-MM-DD)`} value={expiry} onChangeText={setExpiry} />
      <Input placeholder={t("quantity")} keyboardType="number-pad" value={qty} onChangeText={setQty} />
      <Button primary title={t("receive")} disabled={!ready || receive.isPending} onPress={() => receive.mutate()} />
      {receive.error ? <ErrorView error={receive.error} /> : null}
    </Card>
  );
}
