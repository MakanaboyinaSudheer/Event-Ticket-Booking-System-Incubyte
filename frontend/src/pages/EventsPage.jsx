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
  dateRangeToUtcBounds,
  formatCurrency,
  formatDateTime,
  getEventAvailability,
} from "../utils/format.js";

const CATEGORIES = [
  { value: "", label: "All" },
  { value: "concert", label: "Concert" },
  { value: "conference", label: "Conference" },
  { value: "sports", label: "Sports" },
  { value: "theatre", label: "Theatre" },
];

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

function getFilterValidationError(ui) {
  if (ui.fromDate && ui.toDate && ui.fromDate > ui.toDate) {
    return '"From date" must be on or before "To date".';
  }
  const minDollars = ui.minPriceDollars.trim();
  const maxDollars = ui.maxPriceDollars.trim();
  if (minDollars !== "" && maxDollars !== "" && Number(minDollars) > Number(maxDollars)) {
    return "Minimum price cannot exceed maximum price.";
  }
  return null;
}

function toApiFilters(ui, hasRangeError) {
  const minDollars = ui.minPriceDollars.trim();
  const maxDollars = ui.maxPriceDollars.trim();
  const dateBounds = hasRangeError
    ? { from: "", to: "" }
    : dateRangeToUtcBounds(ui.fromDate, ui.toDate);
  return {
    name: ui.name,
    venue: ui.venue,
    category: ui.category,
    from: dateBounds.from,
    to: dateBounds.to,
    min_price:
      !hasRangeError && minDollars !== "" ? Math.round(Number(minDollars) * 100) : "",
    max_price:
      !hasRangeError && maxDollars !== "" ? Math.round(Number(maxDollars) * 100) : "",
    page: ui.page,
    limit: ui.limit,
  };
}

export default function EventsPage() {
  const [filters, setFilters] = useState(INITIAL_FILTERS);
  const [showMoreFilters, setShowMoreFilters] = useState(false);
  const [selectedEvent, setSelectedEvent] = useState(null);

  const filterValidationError = getFilterValidationError(filters);
  const apiFilters = toApiFilters(filters, Boolean(filterValidationError));
  const { data, isLoading, isError, error } = useEventsQuery(apiFilters);

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / filters.limit));

  function updateFilter(patch) {
    setFilters((prev) => ({ ...prev, ...patch, page: 1 }));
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
            onChange={(e) => updateFilter({ name: e.target.value })}
          />
          <Input
            label="Venue"
            placeholder="e.g. Skyline Arena"
            value={filters.venue}
            onChange={(e) => updateFilter({ venue: e.target.value })}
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
              onChange={(e) => updateFilter({ category: e.target.value })}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
            >
              {CATEGORIES.map((cat) => (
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
            <Button
              variant="ghost"
              onClick={() => setFilters(INITIAL_FILTERS)}
              aria-label="Reset filters"
            >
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
              onChange={(e) => updateFilter({ fromDate: e.target.value })}
            />
            <Input
              label="To date"
              type="date"
              value={filters.toDate}
              onChange={(e) => updateFilter({ toDate: e.target.value })}
            />
            <Input
              label="Min price ($)"
              type="number"
              min="0"
              step="1"
              placeholder="0"
              value={filters.minPriceDollars}
              onChange={(e) => updateFilter({ minPriceDollars: e.target.value })}
            />
            <Input
              label="Max price ($)"
              type="number"
              min="0"
              step="1"
              placeholder="500"
              value={filters.maxPriceDollars}
              onChange={(e) => updateFilter({ maxPriceDollars: e.target.value })}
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

      {isLoading ? (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <Skeleton key={idx} className="h-56" />
          ))}
        </div>
      ) : isError ? (
        <EmptyState
          title="Could not load events"
          description={error?.message ?? "Please try again in a moment."}
        />
      ) : items.length === 0 ? (
        <EmptyState
          title="No upcoming events found"
          description="Try clearing or adjusting your search filters."
          action={
            <Button variant="secondary" onClick={() => setFilters(INITIAL_FILTERS)}>
              <Search className="h-4 w-4" aria-hidden="true" />
              Show all upcoming events
            </Button>
          }
        />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
            {items.map((event) => {
              const availability = getEventAvailability(event);
              const buttonLabel =
                availability.key === "sold_out"
                  ? "Sold out"
                  : availability.key === "started"
                    ? "Started"
                    : "Book";

              return (
                <article
                  key={event.id}
                  className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition-shadow hover:shadow-md dark:border-slate-800 dark:bg-slate-900"
                >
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
                        <MapPin
                          className="h-4 w-4 shrink-0 text-slate-400"
                          aria-hidden="true"
                        />
                        <dd className="truncate">{event.venue}</dd>
                      </div>
                      <div className="flex items-center gap-2">
                        <Calendar
                          className="h-4 w-4 shrink-0 text-slate-400"
                          aria-hidden="true"
                        />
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
                    <Button
                      disabled={!availability.bookable}
                      onClick={() => setSelectedEvent(event)}
                    >
                      {buttonLabel}
                    </Button>
                  </div>
                </article>
              );
            })}
          </div>

          <Pagination
            page={filters.page}
            totalPages={totalPages}
            total={total}
            itemLabel="events"
            onPageChange={(nextPage) =>
              setFilters((prev) => ({ ...prev, page: nextPage }))
            }
          />
        </>
      )}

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
