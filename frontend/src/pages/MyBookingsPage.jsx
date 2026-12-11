import { useState } from "react";
import { Link } from "react-router-dom";
import { Calendar, MapPin } from "lucide-react";
import { useCancelBookingMutation, useMyBookingsQuery } from "../api/bookings.js";
import { useAuth } from "../auth/AuthContext.jsx";
import Badge from "../components/Badge.jsx";
import Button from "../components/Button.jsx";
import Card from "../components/Card.jsx";
import EmptyState from "../components/EmptyState.jsx";
import Modal from "../components/Modal.jsx";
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

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">My Bookings</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Review your reservations or cancel confirmed bookings before the event starts.
        </p>
      </div>

      {isLoading ? (
        <div className="space-y-4">
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
        </div>
      ) : isError ? (
        <EmptyState
          title="Could not load bookings"
          description={error?.message ?? "Please try again."}
        />
      ) : bookings.length === 0 ? (
        <EmptyState
          title="No bookings yet"
          description="Browse upcoming events and reserve your first ticket."
          action={
            <Link to="/">
              <Button variant="primary">Browse events</Button>
            </Link>
          }
        />
      ) : (
        <div className="space-y-4">
          {bookings.map((booking) => {
            const event = booking.event;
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
                          <Calendar
                            className="h-4 w-4 text-slate-400"
                            aria-hidden="true"
                          />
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
                    <Button
                      variant="danger"
                      size="sm"
                      onClick={() => setConfirmTarget(booking)}
                    >
                      Cancel booking
                    </Button>
                  ) : null}
                </div>
              </Card>
            );
          })}
        </div>
      )}

      <Modal
        isOpen={Boolean(confirmTarget)}
        title="Cancel booking"
        onClose={() => setConfirmTarget(null)}
      >
        <div className="space-y-4">
          <p className="text-sm text-slate-600 dark:text-slate-300">
            Are you sure you want to cancel your {confirmTarget?.tickets} ticket(s) for{" "}
            <span className="font-semibold text-slate-900 dark:text-white">
              {confirmTarget?.event?.name ?? "this event"}
            </span>
            ? Returned seats will be available to other guests.
          </p>
          <div className="flex justify-end gap-2">
            <Button
              variant="secondary"
              onClick={() => setConfirmTarget(null)}
              disabled={cancelMutation.isPending}
            >
              Keep booking
            </Button>
            <Button
              variant="danger"
              onClick={handleConfirmCancel}
              disabled={cancelMutation.isPending}
            >
              {cancelMutation.isPending ? "Cancelling..." : "Confirm cancellation"}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
