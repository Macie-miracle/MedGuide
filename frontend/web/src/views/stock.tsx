"use client";

import {
  formatDate,
  formatDateTime,
  productName,
  type MessageKey,
  type Pharmacy,
  type ProductLabel,
  type StockBatchInfo,
  type StockFlag,
  type StockRow,
} from "@mediguide/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { useApp } from "@/components/app-context";
import { RequireUser } from "@/components/shell";
import { Async, Empty, ErrorBox, Segmented } from "@/components/ui";
import { api } from "@/lib/api";

const FLAGS: StockFlag[] = ["recall", "expired", "near_expiry", "low_stock"];
const FLAG_ICON: Record<StockFlag, string> = {
  recall: "⚠",
  expired: "⛔",
  near_expiry: "⏳",
  low_stock: "↓",
};

export function FlagBadge({ flag }: { flag: StockFlag }) {
  const { t } = useApp();
  return (
    <span className={`badge flag-${flag}`}>
      <span aria-hidden="true">{FLAG_ICON[flag]}</span>
      {t(`flag_${flag}` as MessageKey)}
    </span>
  );
}

export function StockView() {
  return (
    <RequireUser>
      <Pharmacies />
    </RequireUser>
  );
}

function Pharmacies() {
  const { t } = useApp();
  const list = useQuery({ queryKey: ["pharmacies"], queryFn: () => api.pharmacies() });
  const [chosen, setChosen] = useState<string | null>(null);
  return (
    <div className="stack">
      <h1>{t("navStock")}</h1>
      <Async query={list}>
        {(items) => {
          if (items.length === 0) return <OpenPharmacy />;
          const current = items.find((p) => p.id === chosen) ?? items[0];
          return (
            <>
              {items.length > 1 ? (
                <label className="field" style={{ maxWidth: 320 }}>
                  {t("pharmacy")}
                  <select value={current.id} onChange={(e) => setChosen(e.target.value)}>
                    {items.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                </label>
              ) : null}
              <PharmacyStock key={current.id} pharmacy={current} />
            </>
          );
        }}
      </Async>
    </div>
  );
}

function OpenPharmacy() {
  const { t, canPro } = useApp();
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [licence, setLicence] = useState("");
  const [address, setAddress] = useState("");
  const create = useMutation({
    mutationFn: () => api.createPharmacy({ name, licence_no: licence || null, address: address || null }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["pharmacies"] }),
  });
  return (
    <section className="card stack">
      <p style={{ margin: 0 }}>{t("noPharmacy")}</p>
      {canPro ? (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            create.mutate();
          }}
        >
          <div className="row">
            <label className="field">
              {t("pharmacyName")}
              <input
                required
                minLength={2}
                maxLength={200}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            <label className="field">
              {t("licenceNo")}
              <input maxLength={100} value={licence} onChange={(e) => setLicence(e.target.value)} />
            </label>
            <label className="field">
              {t("address")}
              <input maxLength={500} value={address} onChange={(e) => setAddress(e.target.value)} />
            </label>
          </div>
          {create.error ? <ErrorBox error={create.error} /> : null}
          <div>
            <button className="btn primary" type="submit" disabled={create.isPending}>
              {t("openPharmacy")}
            </button>
          </div>
        </form>
      ) : null}
    </section>
  );
}

function PharmacyStock({ pharmacy }: { pharmacy: Pharmacy }) {
  const { t, lang } = useApp();
  const qc = useQueryClient();
  const [flag, setFlag] = useState<StockFlag | "all">("all");
  const stock = useQuery({
    queryKey: ["stock", pharmacy.id, lang],
    queryFn: () => api.stock(pharmacy.id),
  });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["stock", pharmacy.id] });
    qc.invalidateQueries({ queryKey: ["movements", pharmacy.id] });
  };
  const writeOff = useMutation({
    mutationFn: () => api.writeOffExpired(pharmacy.id),
    onSuccess: refresh,
  });
  const owner = pharmacy.my_role === "owner";

  return (
    <Async query={stock}>
      {(report) => {
        const rows = flag === "all" ? report.items : report.items.filter((r) => r.flags.includes(flag));
        return (
          <div className="stack">
            <section className="card stack">
              <div className="row" style={{ justifyContent: "space-between", alignItems: "baseline" }}>
                <h2 style={{ margin: 0 }}>{pharmacy.name}</h2>
                <span className="muted small">{t("asOf", { date: formatDate(report.as_of, lang) })}</span>
              </div>
              <p className="muted small" style={{ margin: 0 }}>
                {t("stockIntro")}
              </p>
              <Segmented
                ariaLabel={t("navStock")}
                value={flag}
                onChange={setFlag}
                options={[
                  { value: "all", label: `${t("allItems")} (${report.items.length})` },
                  ...FLAGS.map((f) => ({
                    value: f,
                    label: `${t(`flag_${f}` as MessageKey)} (${report.counts[f]})`,
                  })),
                ]}
              />
              {report.counts.expired > 0 ? (
                <div>
                  <button
                    className="btn danger small"
                    disabled={writeOff.isPending}
                    onClick={() => writeOff.mutate()}
                  >
                    {t("writeOffExpired")}
                  </button>
                </div>
              ) : null}
              {writeOff.data ? (
                <p className="small" role="status" style={{ margin: 0 }}>
                  {t("writtenOff", { units: writeOff.data.units })}
                </p>
              ) : null}
              {writeOff.error ? <ErrorBox error={writeOff.error} /> : null}
            </section>

            <Receive pharmacyId={pharmacy.id} onDone={refresh} />

            <section className="card">
              {rows.length === 0 ? (
                <Empty text={t("noStock")} />
              ) : (
                <div className="table-scroll">
                  <table className="data stock">
                    <thead>
                      <tr>
                        <th scope="col">{t("medicineCol")}</th>
                        <th scope="col" className="num">
                          {t("onHand")}
                        </th>
                        <th scope="col">{t("nextExpiry")}</th>
                        <th scope="col" className="num">
                          {t("minQuantity")}
                        </th>
                        <th scope="col" />
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((r) => (
                        <StockLine
                          key={r.product_id}
                          row={r}
                          pharmacyId={pharmacy.id}
                          owner={owner}
                          onDone={refresh}
                        />
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <Movements pharmacyId={pharmacy.id} />
            {owner ? <Members pharmacyId={pharmacy.id} /> : null}
            <p className="muted small">{report.disclaimer}</p>
          </div>
        );
      }}
    </Async>
  );
}

function StockLine({
  row,
  pharmacyId,
  owner,
  onDone,
}: {
  row: StockRow;
  pharmacyId: string;
  owner: boolean;
  onDone: () => void;
}) {
  const { t, lang } = useApp();
  const [open, setOpen] = useState(false);
  const [qty, setQty] = useState("1");
  const [min, setMin] = useState(String(row.min_quantity));
  const dispense = useMutation({
    mutationFn: () => api.dispense(pharmacyId, row.product_id, Number(qty)),
    onSuccess: onDone,
  });
  const threshold = useMutation({
    mutationFn: () => api.setThreshold(pharmacyId, row.product_id, Number(min), row.near_expiry_days),
    onSuccess: onDone,
  });
  return (
    <>
      <tr>
        <td>
          <Link href={`/medicines/${row.medicine_id}`}>{productName(row)}</Link>
          <div className="row" style={{ gap: 4, marginTop: 4 }}>
            {row.flags.map((f) => (
              <FlagBadge key={f} flag={f} />
            ))}
          </div>
        </td>
        <td className="num">{row.on_hand}</td>
        <td>{row.next_expiry ? formatDate(row.next_expiry, lang) : "—"}</td>
        <td className="num">{row.min_quantity}</td>
        <td>
          <button className="btn small" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
            {t("batches")} ({row.batches.length})
          </button>
        </td>
      </tr>
      {open ? (
        <tr className="detail">
          <td colSpan={5}>
            <div className="stack">
              {row.recalls.map((r) => (
                <div key={r.news_item_id} className="alert-error small">
                  <FlagBadge flag="recall" />{" "}
                  <Link href={`/news/${r.news_item_id}`}>{r.headline ?? r.brand_name}</Link>
                </div>
              ))}
              <form
                className="row"
                onSubmit={(e) => {
                  e.preventDefault();
                  dispense.mutate();
                }}
              >
                <label className="field" style={{ maxWidth: 140 }}>
                  {t("quantity")}
                  <input
                    type="number"
                    min={1}
                    max={row.on_hand || 1}
                    required
                    value={qty}
                    onChange={(e) => setQty(e.target.value)}
                  />
                </label>
                <button
                  className="btn primary"
                  type="submit"
                  disabled={dispense.isPending || row.on_hand === 0}
                  style={{ alignSelf: "flex-end" }}
                >
                  {t("dispense")}
                </button>
              </form>
              {dispense.data ? (
                <p className="small" role="status" style={{ margin: 0 }}>
                  {t("dispensedFrom", {
                    qty: dispense.data.dispensed,
                    batches: dispense.data.from_batches
                      .map((b) => `${b.batch_no} × ${b.quantity}`)
                      .join(", "),
                  })}
                </p>
              ) : null}
              {dispense.error ? <ErrorBox error={dispense.error} /> : null}
              <table className="data">
                <thead>
                  <tr>
                    <th scope="col">{t("batchNo")}</th>
                    <th scope="col">{t("expiryDate")}</th>
                    <th scope="col" className="num">
                      {t("quantity")}
                    </th>
                    <th scope="col">{t("adjust")}</th>
                  </tr>
                </thead>
                <tbody>
                  {row.batches.map((b) => (
                    <BatchLine
                      key={b.id}
                      batch={b}
                      pharmacyId={pharmacyId}
                      recalled={row.recalls.length > 0}
                      onDone={onDone}
                    />
                  ))}
                </tbody>
              </table>
              {owner ? (
                <form
                  className="row"
                  onSubmit={(e) => {
                    e.preventDefault();
                    threshold.mutate();
                  }}
                >
                  <label className="field" style={{ maxWidth: 140 }}>
                    {t("minQuantity")}
                    <input type="number" min={0} value={min} onChange={(e) => setMin(e.target.value)} />
                  </label>
                  <button
                    className="btn"
                    type="submit"
                    disabled={threshold.isPending}
                    style={{ alignSelf: "flex-end" }}
                  >
                    {t("setMinimum")}
                  </button>
                </form>
              ) : null}
              {threshold.error ? <ErrorBox error={threshold.error} /> : null}
            </div>
          </td>
        </tr>
      ) : null}
    </>
  );
}

function BatchLine({
  batch,
  pharmacyId,
  recalled,
  onDone,
}: {
  batch: StockBatchInfo;
  pharmacyId: string;
  recalled: boolean;
  onDone: () => void;
}) {
  const { t, lang } = useApp();
  const [delta, setDelta] = useState("");
  const adjust = useMutation({
    mutationFn: (v: { delta: number; reason: "adjust" | "recall_return" }) =>
      api.adjustBatch(pharmacyId, batch.id, v.delta, v.reason),
    onSuccess: () => {
      setDelta("");
      onDone();
    },
  });
  const state =
    batch.state === "expired" ? (
      <FlagBadge flag="expired" />
    ) : batch.state === "near_expiry" ? (
      <FlagBadge flag="near_expiry" />
    ) : null;
  return (
    <tr>
      <td>{batch.batch_no}</td>
      <td>
        {formatDate(batch.expiry_date, lang)}{" "}
        <span className="muted small">
          {batch.days_to_expiry >= 0 ? t("daysLeft", { days: batch.days_to_expiry }) : null}
        </span>{" "}
        {state}
      </td>
      <td className="num">{batch.quantity}</td>
      <td>
        <form
          className="row"
          style={{ gap: 6 }}
          onSubmit={(e) => {
            e.preventDefault();
            if (delta) adjust.mutate({ delta: Number(delta), reason: "adjust" });
          }}
        >
          <input
            type="number"
            aria-label={`${t("adjust")} ${batch.batch_no}`}
            title={t("adjustHint")}
            style={{ width: 90 }}
            value={delta}
            onChange={(e) => setDelta(e.target.value)}
          />
          <button className="btn small" type="submit" disabled={adjust.isPending || !delta}>
            {t("adjust")}
          </button>
          {recalled && batch.quantity > 0 ? (
            <button
              className="btn small danger"
              type="button"
              disabled={adjust.isPending}
              onClick={() => adjust.mutate({ delta: -batch.quantity, reason: "recall_return" })}
            >
              {t("returnForRecall")}
            </button>
          ) : null}
        </form>
        {adjust.error ? <ErrorBox error={adjust.error} /> : null}
      </td>
    </tr>
  );
}

function Receive({ pharmacyId, onDone }: { pharmacyId: string; onDone: () => void }) {
  const { t } = useApp();
  const [q, setQ] = useState("");
  const [product, setProduct] = useState<ProductLabel | null>(null);
  const [batchNo, setBatchNo] = useState("");
  const [expiry, setExpiry] = useState("");
  const [qty, setQty] = useState("");
  const results = useQuery({
    queryKey: ["products", q],
    queryFn: () => api.products(q),
    enabled: q.trim().length >= 2 && !product,
  });
  const receive = useMutation({
    mutationFn: () =>
      api.receive(pharmacyId, {
        product_id: product!.product_id,
        batch_no: batchNo,
        expiry_date: expiry,
        quantity: Number(qty),
      }),
    onSuccess: () => {
      setBatchNo("");
      setQty("");
      setExpiry("");
      onDone();
    },
  });
  return (
    <section className="card stack">
      <h2 style={{ margin: 0 }}>{t("receiveStock")}</h2>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          if (product) receive.mutate();
        }}
      >
        <label className="field">
          {t("chooseProduct")}
          <input
            value={product ? productName(product) : q}
            onChange={(e) => {
              setProduct(null);
              setQ(e.target.value);
            }}
            autoComplete="off"
          />
        </label>
        {!product && results.data && results.data.length > 0 ? (
          <ul className="pick-list" role="listbox" aria-label={t("chooseProduct")}>
            {results.data.map((p) => (
              <li key={p.product_id}>
                <button type="button" role="option" aria-selected={false} onClick={() => setProduct(p)}>
                  {productName(p)}
                </button>
              </li>
            ))}
          </ul>
        ) : null}
        <div className="row">
          <label className="field">
            {t("batchNo")}
            <input required maxLength={64} value={batchNo} onChange={(e) => setBatchNo(e.target.value)} />
          </label>
          <label className="field">
            {t("expiryDate")}
            <input required type="date" value={expiry} onChange={(e) => setExpiry(e.target.value)} />
          </label>
          <label className="field">
            {t("quantity")}
            <input required type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} />
          </label>
          <button
            className="btn primary"
            type="submit"
            disabled={!product || receive.isPending}
            style={{ alignSelf: "flex-end" }}
          >
            {t("receive")}
          </button>
        </div>
        {receive.error ? <ErrorBox error={receive.error} /> : null}
      </form>
    </section>
  );
}

function Movements({ pharmacyId }: { pharmacyId: string }) {
  const { t, lang } = useApp();
  const moves = useQuery({
    queryKey: ["movements", pharmacyId],
    queryFn: () => api.movements(pharmacyId, undefined, 20),
  });
  return (
    <section className="card stack">
      <h2 style={{ margin: 0 }}>{t("movements")}</h2>
      <Async query={moves}>
        {(items) =>
          items.length === 0 ? (
            <Empty />
          ) : (
            <div className="table-scroll">
              <table className="data">
                <tbody>
                  {items.map((m) => (
                    <tr key={m.id}>
                      <td className="small muted">{formatDateTime(m.at, lang)}</td>
                      <td>{t(`reason_${m.reason}` as MessageKey)}</td>
                      <td className="num">{m.qty_delta > 0 ? `+${m.qty_delta}` : m.qty_delta}</td>
                      <td>
                        {productName(m)} · {m.batch_no}
                      </td>
                      <td className="small muted">{m.by}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        }
      </Async>
    </section>
  );
}

function Members({ pharmacyId }: { pharmacyId: string }) {
  const { t, user } = useApp();
  const qc = useQueryClient();
  const detail = useQuery({ queryKey: ["pharmacy", pharmacyId], queryFn: () => api.pharmacy(pharmacyId) });
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<"staff" | "owner">("staff");
  const done = () => qc.invalidateQueries({ queryKey: ["pharmacy", pharmacyId] });
  const add = useMutation({
    mutationFn: () => api.addMember(pharmacyId, email, role),
    onSuccess: () => {
      setEmail("");
      done();
    },
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.removeMember(pharmacyId, id),
    onSuccess: done,
  });
  return (
    <section className="card stack">
      <h2 style={{ margin: 0 }}>{t("members")}</h2>
      <Async query={detail}>
        {(d) => (
          <ul className="plain">
            {d.members.map((m) => (
              <li key={m.user_id} className="row" style={{ justifyContent: "space-between" }}>
                <span>
                  {m.email} · {t(`pharmacyRole_${m.role}` as MessageKey)}
                </span>
                {m.email !== user?.email ? (
                  <button
                    className="btn small"
                    onClick={() => remove.mutate(m.user_id)}
                    disabled={remove.isPending}
                  >
                    {t("remove")}
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </Async>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          add.mutate();
        }}
      >
        <label className="field">
          {t("email")}
          <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="field">
          {t("roleCol")}
          <select value={role} onChange={(e) => setRole(e.target.value as "staff" | "owner")}>
            <option value="staff">{t("pharmacyRole_staff")}</option>
            <option value="owner">{t("pharmacyRole_owner")}</option>
          </select>
        </label>
        <button className="btn" type="submit" disabled={add.isPending} style={{ alignSelf: "flex-end" }}>
          {t("addMember")}
        </button>
      </form>
      {add.error ? <ErrorBox error={add.error} /> : null}
      {remove.error ? <ErrorBox error={remove.error} /> : null}
    </section>
  );
}
