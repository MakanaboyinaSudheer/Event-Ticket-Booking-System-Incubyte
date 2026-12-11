import { describe, expect, it } from "vitest";
import {
  dateRangeToUtcBounds,
  formatCurrency,
  fromDatetimeLocalValue,
  getEventAvailability,
  toDatetimeLocalValue,
} from "./format.js";

describe("date and formatting helpers", () => {
  it("converts local date bounds inclusively from 00:00:00.000 to 23:59:59.999 in UTC ISO", () => {
    const { from, to } = dateRangeToUtcBounds("2026-12-20", "2026-12-20");

    const expectedStart = new Date(2026, 11, 20, 0, 0, 0, 0).toISOString();
    const expectedEnd = new Date(2026, 11, 20, 23, 59, 59, 999).toISOString();

    expect(from).toBe(expectedStart);
    expect(to).toBe(expectedEnd);
    expect(new Date(to).getTime() - new Date(from).getTime()).toBe(86_399_999);
  });

  it("handles month/year rollovers and rejects invalid calendar dates", () => {
    const valid = dateRangeToUtcBounds("2026-12-31", "2027-01-01");
    expect(valid.from).toBe(new Date(2026, 11, 31, 0, 0, 0, 0).toISOString());
    expect(valid.to).toBe(new Date(2027, 0, 1, 23, 59, 59, 999).toISOString());

    const invalid = dateRangeToUtcBounds("2026-02-30", "not-a-date");
    expect(invalid).toEqual({ from: "", to: "" });
  });

  it("round-trips datetime-local strings without dropping UTC precision", () => {
    const localInput = "2026-06-15T20:30";
    const utcIso = fromDatetimeLocalValue(localInput);
    expect(utcIso.endsWith("Z")).toBe(true);
    expect(toDatetimeLocalValue(utcIso)).toBe(localInput);
    expect(fromDatetimeLocalValue("")).toBe("");
    expect(toDatetimeLocalValue("invalid")).toBe("");
  });

  it("formats cents as USD and derives availability states cleanly", () => {
    expect(formatCurrency(4599)).toBe("$45.99");
    expect(formatCurrency(NaN)).toBe("$0.00");

    const now = Date.UTC(2026, 11, 10, 12, 0, 0);
    expect(
      getEventAvailability(
        {
          starts_at: new Date(now - 1).toISOString(),
          seats_available: 10,
          total_seats: 20,
        },
        now,
      ).key,
    ).toBe("started");
    expect(
      getEventAvailability(
        { starts_at: new Date(now).toISOString(), seats_available: 10, total_seats: 20 },
        now,
      ).key,
    ).toBe("started");
    expect(
      getEventAvailability(
        {
          starts_at: new Date(now + 60_000).toISOString(),
          seats_available: 0,
          total_seats: 20,
        },
        now,
      ).key,
    ).toBe("sold_out");
    expect(
      getEventAvailability(
        {
          starts_at: new Date(now + 60_000).toISOString(),
          seats_available: 3,
          total_seats: 100,
        },
        now,
      ).key,
    ).toBe("selling_fast");
    expect(
      getEventAvailability(
        {
          starts_at: new Date(now + 60_000).toISOString(),
          seats_available: 50,
          total_seats: 100,
        },
        now,
      ).key,
    ).toBe("available");
  });
});
