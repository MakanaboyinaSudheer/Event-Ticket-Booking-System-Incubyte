/**
 * Formatting, date-bound, and availability helpers. Money stays in integer cents
 * everywhere except at the display edge (document 3, section 3.5).
 */

export const EVENT_CATEGORIES = [
  { value: "concert", label: "Concert" },
  { value: "conference", label: "Conference" },
  { value: "sports", label: "Sports" },
  { value: "theatre", label: "Theatre" },
];

const SELLING_FAST_MIN_SEATS = 5;
const SELLING_FAST_RATIO = 0.15;

export function dollarsToCents(rawDollars) {
  const trimmed = String(rawDollars ?? "").trim();
  if (!trimmed) return "";
  return Math.round(Number(trimmed) * 100);
}

export function getBookingButtonLabel(availabilityKey, availableLabel = "Book") {
  if (availabilityKey === "sold_out") return "Sold out";
  if (availabilityKey === "started") return "Started";
  return availableLabel;
}

export function formatCurrency(cents) {
  const safeCents = Number.isFinite(cents) ? cents : 0;
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
  }).format(safeCents / 100);
}

export function formatDateTime(isoUtc) {
  const date = new Date(isoUtc);
  if (Number.isNaN(date.getTime())) {
    return "Invalid date";
  }
  return new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function toDatetimeLocalValue(isoUtc) {
  if (!isoUtc) return "";
  const date = new Date(isoUtc);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function fromDatetimeLocalValue(localStr) {
  if (!localStr) return "";
  const date = new Date(localStr);
  if (Number.isNaN(date.getTime())) return "";
  return date.toISOString();
}

function parseLocalDateParts(dateStr) {
  if (!dateStr || typeof dateStr !== "string") return null;
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr.trim());
  if (!match) return null;
  const year = Number(match[1]);
  const monthIndex = Number(match[2]) - 1;
  const day = Number(match[3]);
  const check = new Date(year, monthIndex, day, 0, 0, 0, 0);
  // Reject calendar rollovers such as 2026-02-30 becoming March 2 in JS Date.
  if (
    check.getFullYear() !== year ||
    check.getMonth() !== monthIndex ||
    check.getDate() !== day
  ) {
    return null;
  }
  return { year, monthIndex, day };
}

/**
 * Convert YYYY-MM-DD local calendar dates into inclusive UTC ISO bounds:
 * start of `fromDate` (00:00:00.000 local) and end of `toDate` (23:59:59.999 local).
 */
export function dateRangeToUtcBounds(fromDate, toDate) {
  let from = "";
  let to = "";
  const fromParts = parseLocalDateParts(fromDate);
  if (fromParts) {
    from = new Date(
      fromParts.year,
      fromParts.monthIndex,
      fromParts.day,
      0,
      0,
      0,
      0,
    ).toISOString();
  }
  const toParts = parseLocalDateParts(toDate);
  if (toParts) {
    to = new Date(
      toParts.year,
      toParts.monthIndex,
      toParts.day,
      23,
      59,
      59,
      999,
    ).toISOString();
  }
  return { from, to };
}

export function isEventStarted(startsAtIso, nowMs = Date.now()) {
  const startsMs = new Date(startsAtIso).getTime();
  // Fail closed when start date cannot be parsed so invalid dates are not bookable.
  if (Number.isNaN(startsMs)) return true;
  return startsMs <= nowMs;
}

export function getEventAvailability(event, nowMs = Date.now()) {
  if (isEventStarted(event.starts_at, nowMs)) {
    return { key: "started", label: "Started", variant: "neutral", bookable: false };
  }
  if (event.seats_available <= 0) {
    return { key: "sold_out", label: "Sold out", variant: "danger", bookable: false };
  }
  const threshold = Math.max(
    SELLING_FAST_MIN_SEATS,
    Math.ceil(event.total_seats * SELLING_FAST_RATIO),
  );
  if (event.seats_available <= threshold) {
    return {
      key: "selling_fast",
      label: "Selling fast",
      variant: "warning",
      bookable: true,
    };
  }
  return { key: "available", label: "Available", variant: "success", bookable: true };
}
