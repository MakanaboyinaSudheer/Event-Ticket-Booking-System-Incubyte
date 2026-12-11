import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Calendar, MapPin, Ticket } from "lucide-react";
import { useEventQuery } from "../api/events.js";
import Badge from "../components/Badge.jsx";
import BookingModal from "../components/BookingModal.jsx";
import Button from "../components/Button.jsx";
import Card from "../components/Card.jsx";
import EmptyState from "../components/EmptyState.jsx";
import Skeleton from "../components/Skeleton.jsx";
import {
  formatCurrency,
  formatDateTime,
  getBookingButtonLabel,
  getEventAvailability,
} from "../utils/format.js";

export default function EventDetailPage() {
  const { id } = useParams();
  const { data: event, isLoading, isError, error } = useEventQuery(id);
  const [modalOpen, setModalOpen] = useState(false);

  if (isLoading) {
    return <Skeleton className="h-64" />;
  }

  if (isError || !event) {
    return (
      <EmptyState
        title="Event not found"
        description={error?.message ?? "This event may have been removed."}
        action={
          <Link to="/">
            <Button variant="secondary">Back to events</Button>
          </Link>
        }
      />
    );
  }

  const availability = getEventAvailability(event);
  const buttonLabel = getBookingButtonLabel(availability.key, "Book tickets");

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        Back to events
      </Link>

      <Card className="p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Badge variant="info" className="capitalize">
            {event.category}
          </Badge>
          <Badge variant={availability.variant}>{availability.label}</Badge>
        </div>

        <h1 className="mt-4 text-2xl font-bold text-slate-900 sm:text-3xl dark:text-white">
          {event.name}
        </h1>
        <p className="mt-1 font-mono text-xs text-slate-500 dark:text-slate-400">
          Code: {event.event_code}
        </p>

        <dl className="mt-6 grid grid-cols-1 gap-4 border-y border-slate-200 py-5 sm:grid-cols-3 dark:border-slate-800">
          <div className="flex items-start gap-2.5">
            <MapPin className="mt-0.5 h-5 w-5 text-slate-400" aria-hidden="true" />
            <div>
              <dt className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Venue
              </dt>
              <dd className="text-sm font-medium text-slate-900 dark:text-slate-100">
                {event.venue}
              </dd>
            </div>
          </div>
          <div className="flex items-start gap-2.5">
            <Calendar className="mt-0.5 h-5 w-5 text-slate-400" aria-hidden="true" />
            <div>
              <dt className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Starts at
              </dt>
              <dd className="text-sm font-medium text-slate-900 dark:text-slate-100">
                {formatDateTime(event.starts_at)}
              </dd>
            </div>
          </div>
          <div className="flex items-start gap-2.5">
            <Ticket className="mt-0.5 h-5 w-5 text-slate-400" aria-hidden="true" />
            <div>
              <dt className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Availability
              </dt>
              <dd className="text-sm font-medium text-slate-900 dark:text-slate-100">
                {event.seats_available} / {event.total_seats} seats left
              </dd>
            </div>
          </div>
        </dl>

        <div className="mt-6 flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-xs uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Ticket price
            </p>
            <p className="text-2xl font-bold text-slate-900 dark:text-white">
              {formatCurrency(event.price_cents)}
            </p>
          </div>
          <Button
            size="lg"
            disabled={!availability.bookable}
            onClick={() => setModalOpen(true)}
          >
            {buttonLabel}
          </Button>
        </div>
      </Card>

      {/* Mounting conditionally with key={event.id} resets modal quantity & errors on reopen. */}
      {modalOpen ? (
        <BookingModal
          key={event.id}
          event={event}
          isOpen={true}
          onClose={() => setModalOpen(false)}
        />
      ) : null}
    </div>
  );
}
