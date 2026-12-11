/**
 * Formatting and availability helpers. Money stays in integer cents everywhere
 * except at the display edge (document 3, section 3.5).
 */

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

export function isEventStarted(startsAtIso, nowMs = Date.now()) {
  const startsMs = new Date(startsAtIso).getTime();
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
  const threshold = Math.max(5, Math.ceil(event.total_seats * 0.15));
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
