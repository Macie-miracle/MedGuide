import type { MessageKey, StockFlag } from "@mediguide/core";
import { Badge } from "@/components/ui";
import { useApp } from "@/lib/app-context";

const FLAG_ICON: Record<StockFlag, string> = { recall: "⚠", expired: "⛔", near_expiry: "⏳", low_stock: "↓" };

/** Stock status: always an icon and a word, never colour alone. */
export function FlagBadge({ flag }: { flag: StockFlag }) {
  const { t } = useApp();
  return (
    <Badge tone={flag === "recall" || flag === "expired" ? "urgent" : "claim"}>
      {`${FLAG_ICON[flag]} ${t(`flag_${flag}` as MessageKey)}`}
    </Badge>
  );
}
