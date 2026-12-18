import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { BarChart } from "@/views/trends";

vi.mock("@/components/app-context", async () => {
  const { t } = await import("@mediguide/core");
  return { useApp: () => ({ t: (k: never, v?: never) => t("en", k, v), lang: "en" }) };
});

describe("BarChart", () => {
  const bars = [
    { key: "C", name: "Cardiovascular", value: 2, previous: 1 },
    { key: "A", name: "Alimentary", value: 5, previous: 0 },
  ];

  it("sorts bars by size and labels each one", () => {
    render(<BarChart title="By ATC group" bars={bars} lang="en" />);
    const rows = screen.getAllByRole("listitem");
    expect(rows[0]).toHaveAttribute("aria-label", "Alimentary: 5 (Previous period: 0)");
    expect(rows[1]).toHaveAttribute("aria-label", "Cardiovascular: 2 (Previous period: 1)");
  });

  it("offers a table view", () => {
    render(<BarChart title="By ATC group" bars={bars} lang="en" />);
    fireEvent.click(screen.getByRole("button", { name: "Table" }));
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getAllByRole("row")).toHaveLength(3);
  });
});
