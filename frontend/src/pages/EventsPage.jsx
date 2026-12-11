import { useState } from "react";
import { Link } from "react-router-dom";
import { Calendar, MapPin, Search, SlidersHorizontal } from "lucide-react";
import { useEventsQuery } from "../api/events.js";
import Badge from "../components/Badge.jsx";
import BookingModal from "../components/BookingModal.jsx";
import Button from "../components/Button.jsx";
import Card from "../components/Card.jsx";
import EmptyState from "../components/EmptyState.jsx";
import Input from "../components/Input.jsx";
import Pagination from "../components/Pagination.jsx";
import Skeleton from "../components/Skeleton.jsx";
import {
  EVENT_CATEGORIES,
  dateRangeToUtcBounds,
  dollarsToCents,
  formatCurrency,
  formatDateTime,
  getBookingButtonLabel,
  getEventAvailability,
} from "../utils/format.js";

const FILTER_CATEGORIES = [{ value: "", label: "All" }, ...EVENT_CATEGORIES];

const INITIAL_FILTERS = {
  name: "",
  venue: "",
  category: "",
  fromDate: "",
  toDate: "",
  minPriceDollars: "",
  maxPriceDollars: "",
  page: 1,
  limit: 12,
};

function getRangeValidationError(filters) {
  // YYYY-MM-DD strings preserve chronological order under lexicographical comparison.
  if (filters.fromDate && filters.toDate && filters.fromDate > filters.toDate) {
    return '"From date" must be on or before "To date".';
  }
  const minDollars = filters.minPriceDollars.trim();
  const maxDollars = filters.maxPriceDollars.trim();
  if (minDollars !== "" && maxDollars !== "" && Number(minDollars) > Number(maxDollars)) {
    return "Minimum price cannot exceed maximum price.";
  }
  return null;
}

function toApiFilters(filters) {
  const hasDateError = Boolean(
    filters.fromDate && filters.toDate && filters.fromDate > filters.toDate,
  );
  const dateBounds = hasDateError
    ? { from: "", to: "" }
    : dateRangeToUtcBounds(filters.fromDate, filters.toDate);

  const minCents = dollarsToCents(filters.minPriceDollars);
  const maxCents = dollarsToCents(filters.maxPriceDollars);
  const hasPriceError = minCents !== "" && maxCents !== "" && minCents > maxCents;

  return {
    name: filters.name,
    venue: filters.venue,
    category: filters.category,
    from: dateBounds.from,
    to: dateBounds.to,
    min_price: hasPriceError ? "" : minCents,
    max_price: hasPriceError ? "" : maxCents,
    page: filters.page,
    limit: filters.limit,
  };
}

function EventCard({ event, onSelectEvent }) {
  const availability = getEventAvailability(event);
  const buttonLabel = getBookingButtonLabel(availability.key, "Book");

  return (
    <article className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition-shadow hover:shadow-md dark:border-slate-800 dark:bg-slate-900">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Badge variant="info" className="capitalize">
            {event.category}
          </Badge>
          <Badge variant={availability.variant}>{availability.label}</Badge>
        </div>

        <h2 className="mt-3 text-lg font-semibold text-slate-900 dark:text-slate-100">
          <Link
            to={`/events/${event.id}`}
            className="hover:text-indigo-600 focus-visible:outline-none focus-visible:underline dark:hover:text-indigo-400"
          >
            {event.name}
          </Link>
        </h2>
        <p className="mt-0.5 text-xs font-mono text-slate-500 dark:text-slate-400">
          {event.event_code}
        </p>

        <dl className="mt-4 space-y-1.5 text-sm text-slate-600 dark:text-slate-300">
          <div className="flex items-center gap-2">
            <MapPin className="h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
            <dd className="truncate">{event.venue}</dd>
          </div>
          <div className="flex items-center gap-2">
            <Calendar className="h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
            <dd>{formatDateTime(event.starts_at)}</dd>
          </div>
        </dl>
      </div>

      <div className="mt-5 flex items-center justify-between gap-3 border-t border-slate-100 pt-4 dark:border-slate-800">
        <div>
          <p className="text-lg font-bold text-slate-900 dark:text-white">
            {formatCurrency(event.price_cents)}
          </p>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {event.seats_available} of {event.total_seats} seats left
          </p>
        </div>
        <Button disabled={!availability.bookable} onClick={() => onSelectEvent(event)}>
          {buttonLabel}
        </Button>
      </div>
    </article>
  );
}

export default function EventsPage() {
  const [filters, setFilters] = useState(INITIAL_FILTERS);
  const [showMoreFilters, setShowMoreFilters] = useState(false);
  const [selectedEvent, setSelectedEvent] = useState(null);

  const filterValidationError = getRangeValidationError(filters);
  const { data, isLoading, isError, error } = useEventsQuery(toApiFilters(filters));

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / filters.limit));

  function updateFilterField(field) {
    // Changing any filter resets pagination back to page 1.
    return (event) => {
      setFilters((prev) => ({ ...prev, [field]: event.target.value, page: 1 }));
    };
  }

  function resetFilters() {
    setFilters(INITIAL_FILTERS);
  }

  function renderCatalogBody() {
    if (isLoading) {
      return (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <Skeleton key={idx} className="h-56" />
          ))}
        </div>
      );
    }

    if (isError) {
      return (
        <EmptyState
          title="Could not load events"
          description={error?.message ?? "Please try again in a moment."}
        />
      );
    }

    if (items.length === 0) {
      return (
        <EmptyState
          title="No upcoming events found"
          description="Try clearing or adjusting your search filters."
          action={
            <Button variant="secondary" onClick={resetFilters}>
              <Search className="h-4 w-4" aria-hidden="true" />
              Show all upcoming events
            </Button>
          }
        />
      );
    }

    return (
      <>
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
          {items.map((event) => (
            <EventCard key={event.id} event={event} onSelectEvent={setSelectedEvent} />
          ))}
        </div>

        <Pagination
          page={filters.page}
          totalPages={totalPages}
          total={total}
          itemLabel="events"
          onPageChange={(nextPage) => setFilters((prev) => ({ ...prev, page: nextPage }))}
        />
      </>
    );
  }

  return (
    <div className="space-y-8">
      <section className="rounded-2xl bg-gradient-to-br from-indigo-600 via-indigo-700 to-violet-700 p-6 text-white shadow-md sm:p-8">
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
          Event Ticket Booking
        </h1>
        <p className="mt-2 max-w-2xl text-sm text-indigo-100 sm:text-base">
          Discover concerts, conferences, sports fixtures, and theatre performances—and
          reserve verified seats in seconds.
        </p>
      </section>

      <Card className="p-4 sm:p-5">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Input
            label="Search by event name"
            placeholder="e.g. Jazz, Summit..."
            value={filters.name}
            onChange={updateFilterField("name")}
          />
          <Input
            label="Venue"
            placeholder="e.g. Skyline Arena"
            value={filters.venue}
            onChange={updateFilterField("venue")}
          />
          <div className="flex flex-col gap-1.5">
            <label
              htmlFor="category-filter"
              className="text-sm font-medium text-slate-700 dark:text-slate-200"
            >
              Category
            </label>
            <select
              id="category-filter"
              value={filters.category}
              onChange={updateFilterField("category")}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
            >
              {FILTER_CATEGORIES.map((cat) => (
                <option key={cat.value || "all"} value={cat.value}>
                  {cat.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-end gap-2">
            <Button
              variant="secondary"
              className="w-full"
              onClick={() => setShowMoreFilters((prev) => !prev)}
            >
              <SlidersHorizontal className="h-4 w-4" aria-hidden="true" />
              {showMoreFilters ? "Fewer filters" : "Date & price"}
            </Button>
            <Button variant="ghost" onClick={resetFilters} aria-label="Reset filters">
              Reset
            </Button>
          </div>
        </div>

        {showMoreFilters ? (
          <div className="mt-4 grid grid-cols-1 gap-3 border-t border-slate-200 pt-4 sm:grid-cols-2 lg:grid-cols-4 dark:border-slate-800">
            <Input
              label="From date"
              type="date"
              value={filters.fromDate}
              onChange={updateFilterField("fromDate")}
            />
            <Input
              label="To date"
              type="date"
              value={filters.toDate}
              onChange={updateFilterField("toDate")}
            />
            <Input
              label="Min price ($)"
              type="number"
              min="0"
              step="1"
              placeholder="0"
              value={filters.minPriceDollars}
              onChange={updateFilterField("minPriceDollars")}
            />
            <Input
              label="Max price ($)"
              type="number"
              min="0"
              step="1"
              placeholder="500"
              value={filters.maxPriceDollars}
              onChange={updateFilterField("maxPriceDollars")}
            />
          </div>
        ) : null}
        {filterValidationError ? (
          <p
            role="alert"
            className="mt-3 text-sm font-medium text-rose-600 dark:text-rose-400"
          >
            {filterValidationError}
          </p>
        ) : null}
      </Card>

      {renderCatalogBody()}

      {/* key={selectedEvent.id} resets internal modal quantity and error state per event. */}
      {selectedEvent ? (
        <BookingModal
          key={selectedEvent.id}
          event={selectedEvent}
          isOpen={true}
          onClose={() => setSelectedEvent(null)}
        />
      ) : null}
    </div>
  );
}
