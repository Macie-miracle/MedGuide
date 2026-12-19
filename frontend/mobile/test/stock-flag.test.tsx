import { describe, expect, it, jest } from "@jest/globals";
import { render, screen } from "@testing-library/react-native";
import { FlagBadge } from "@/components/stock-flag";

jest.mock("@/lib/app-context", () => ({
  useApp: () => ({
    lang: "km",
    t: (k: never, v?: never) => jest.requireActual<typeof import("@mediguide/core")>("@mediguide/core").t("km", k, v),
  }),
}));

describe("FlagBadge", () => {
  it("shows an icon and a translated word", async () => {
    await render(<FlagBadge flag="expired" />);
    expect(screen.getByText("⛔ ផុតកំណត់")).toBeTruthy();
  });
});
