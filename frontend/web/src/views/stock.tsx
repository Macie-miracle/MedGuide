"use client";

import { useApp } from "@/components/app-context";

export function StockView() {
  const { t } = useApp();
  return (
    <div className="stack">
      <h1>{t("navStock")}</h1>
      <div className="card">
        <p style={{ margin: 0 }}>{t("stockComingSoon")}</p>
      </div>
    </div>
  );
}
