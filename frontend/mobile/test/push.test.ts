import { describe, expect, it, jest } from "@jest/globals";
import { routeForNotification } from "@/lib/push";
jest.mock("expo-notifications", () => ({
  setNotificationHandler: jest.fn(),
  AndroidImportance: { MAX: 5, DEFAULT: 3 },
}));


describe("routeForNotification", () => {
  it("opens the news item named in the push data", () => {
    expect(routeForNotification({ news_item_id: "d6e93362-45b2-4857-9fc6-6d37685ec8f3", urgent: true })).toBe(
      "/news/d6e93362-45b2-4857-9fc6-6d37685ec8f3",
    );
  });

  it("ignores missing or malformed ids", () => {
    expect(routeForNotification(undefined)).toBeNull();
    expect(routeForNotification({ news_item_id: "../../settings" })).toBeNull();
    expect(routeForNotification({ news_item_id: 42 })).toBeNull();
  });
});
