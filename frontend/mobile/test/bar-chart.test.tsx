import { describe, expect, it, jest } from "@jest/globals";
import { fireEvent, render, screen } from "@testing-library/react-native";
import { BarChart } from "@/components/bar-chart";

jest.mock("@/lib/app-context", () => ({
  useApp: () => ({
    lang: "en",
    t: (k: never, v?: never) => jest.requireActual<typeof import("@mediguide/core")>("@mediguide/core").t("en", k, v),
    meta: undefined,
  }),
}));

describe("BarChart", () => {
  const bars = [
    { key: "C", name: "Cardiovascular", value: 2, previous: 1 },
    { key: "A", name: "Alimentary", value: 5, previous: 0 },
  ];

  it("labels every bar for screen readers, largest first", async () => {
    await render(<BarChart title="By ATC group" bars={bars} />);
    expect(screen.getByLabelText("Alimentary: 5 (Previous period: 0)")).toBeTruthy();
    expect(screen.getByLabelText("Cardiovascular: 2 (Previous period: 1)")).toBeTruthy();
    const order = screen.getAllByTestId(/^bar-/).map((n) => n.props.testID);
    expect(order).toEqual(["bar-A", "bar-C"]);
  });

  it("switches to a table", async () => {
    await render(<BarChart title="By ATC group" bars={bars} />);
    await fireEvent.press(screen.getByText("Table"));
    expect(screen.queryAllByTestId(/^bar-/)).toHaveLength(0);
    expect(screen.getByText("Chart")).toBeTruthy();
  });
});
