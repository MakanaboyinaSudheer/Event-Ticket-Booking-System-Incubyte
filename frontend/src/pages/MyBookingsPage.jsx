import { useState } from "react";
import { Link } from "react-router-dom";
import { Calendar, MapPin } from "lucide-react";
import { useCancelBookingMutation, useMyBookingsQuery } from "../api/bookings.js";
import { useAuth } from "../auth/AuthContext.jsx";
import Badge from "../components/Badge.jsx";
import Button from "../components/Button.jsx";
import Card from "../components/Card.jsx";
import ConfirmModal from "../components/ConfirmModal.jsx";
import EmptyState from "../components/EmptyState.jsx";
import Skeleton from "../components/Skeleton.jsx";
import { useToast } from "../components/ToastContext.jsx";
import { formatCurrency, formatDateTime, isEventStarted } from "../utils/format.js";

export default function MyBookingsPage() {
  const { isAuthenticated } = useAuth();
  const { showToast } = useToast();
  const { data, isLoading, isError, error } = useMyBookingsQuery(isAuthenticated);
  const cancelMutation = useCancelBookingMutation();
  const [confirmTarget, setConfirmTarget] = useState(null);

  const bookings = data?.items ?? [];

  async function handleConfirmCancel() {
    if (!confirmTarget) return;
    try {
      await cancelMutation.mutateAsync(confirmTarget.id);
      showToast("Booking cancelled and seats returned.", "success");
      setConfirmTarget(null);
    } catch (err) {
      showToast(err.message ?? "Could not cancel booking.", "error");
    }
  }

  function renderBookingsList() {
    if (isLoading) {
      return (
        <div className="space-y-4">
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
        </div>
      );
    }

    if (isError) {
      return (
        <EmptyState
          title="Could not load bookings"
          description={error?.message ?? "Please try again."}
        />
      );
    }

    if (bookings.length === 0) {
      return (
        <EmptyState
          title="No bookings yet"
          description="Browse upcoming events and reserve your first ticket."
          action={
            <Link to="/">
              <Button variant="primary">Browse events</Button>
            </Link>
          }
        />
      );
    }

    return (
      <div className="space-y-4">
        {bookings.map((booking) => {
          const event = booking.event;
          // Fail closed when event snapshot is absent so stale bookings cannot be cancelled blind.
          const started = event ? isEventStarted(event.starts_at) : true;
          const canCancel = booking.status === "confirmed" && !started;

          return (
            <Card key={booking.id} className="p-5">
              <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                      {event?.name ?? `Event #${booking.event_id}`}
                    </h2>
                    <Badge
                      variant={booking.status === "confirmed" ? "success" : "neutral"}
                    >
                      {booking.status === "confirmed" ? "Confirmed" : "Cancelled"}
                    </Badge>
                  </div>

                  {event ? (
                    <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-600 dark:text-slate-300">
                      <span className="inline-flex items-center gap-1.5">
                        <MapPin className="h-4 w-4 text-slate-400" aria-hidden="true" />
                        {event.venue}
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <Calendar className="h-4 w-4 text-slate-400" aria-hidden="true" />
                        {formatDateTime(event.starts_at)}
                      </span>
                    </div>
                  ) : null}

                  <p className="text-sm text-slate-600 dark:text-slate-400">
                    {booking.tickets} ticket(s) ×{" "}
                    {formatCurrency(booking.unit_price_cents)} ={" "}
                    <span className="font-semibold text-slate-900 dark:text-white">
                      {formatCurrency(booking.total_cents)}
                    </span>{" "}
                    · Booked {formatDateTime(booking.booked_at)}
                  </p>
                </div>

                {canCancel ? (
                  <div className="flex justify-end gap-2">
                    {booking.status === "confirmed" ? (
                      <Link to={`/tickets/${booking.id}`}>
                        <Button variant="secondary" size="sm">
                          View tickets
                        </Button>
                      </Link>
                    ) : null}
                    <Button
                      variant="danger"
                      size="sm"
                      onClick={() => setConfirmTarget(booking)}
                    >
                      Cancel booking
                    </Button>
                  </div>
                ) : null}
              </div>
            </Card>
          );
        })}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">My Bookings</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Review your reservations or cancel confirmed bookings before the event starts.
        </p>
      </div>

      {renderBookingsList()}

      <ConfirmModal
        isOpen={Boolean(confirmTarget)}
        title="Cancel booking"
        cancelLabel="Keep booking"
        confirmLabel="Confirm cancellation"
        pendingLabel="Cancelling..."
        isPending={cancelMutation.isPending}
        onConfirm={handleConfirmCancel}
        onClose={() => setConfirmTarget(null)}
      >
        Are you sure you want to cancel your {confirmTarget?.tickets} ticket(s) for{" "}
        <span className="font-semibold text-slate-900 dark:text-white">
          {confirmTarget?.event?.name ?? "this event"}
        </span>
        ? Returned seats will be available to other guests.
      </ConfirmModal>
    </div>
  );
}
