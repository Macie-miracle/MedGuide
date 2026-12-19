import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { FlagBadge } from "@/views/stock";

vi.mock("@/lib/api", () => ({ api: {} }));
vi.mock("@/components/app-context", async () => {
  const { t } = await import("@mediguide/core");
  return { useApp: () => ({ t: (k: never, v?: never) => t("km", k, v), lang: "km" }) };
});

describe("FlagBadge", () => {
  it("pairs the status colour with an icon and a translated word", () => {
    render(<FlagBadge flag="near_expiry" />);
    const badge = screen.getByText("ជិតផុតកំណត់").closest(".badge");
    expect(badge).toHaveClass("flag-near_expiry");
    expect(badge).toHaveTextContent("⏳");
  });
});
