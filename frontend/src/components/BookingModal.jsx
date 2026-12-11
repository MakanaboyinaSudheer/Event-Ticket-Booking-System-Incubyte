import { useState } from "react";
import { Link } from "react-router-dom";
import { Minus, Plus } from "lucide-react";
import { useBookTicketsMutation } from "../api/bookings.js";
import { useAuth } from "../auth/AuthContext.jsx";
import { formatCurrency, formatDateTime } from "../utils/format.js";
import Button from "./Button.jsx";
import Modal from "./Modal.jsx";
import { useToast } from "./ToastContext.jsx";

function createIdempotencyKey() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `book-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

// Callers render BookingModal conditionally with key={event.id} so state resets on close/switch.
export default function BookingModal({ event, isOpen, onClose }) {
  const { isAuthenticated } = useAuth();
  const { showToast } = useToast();
  const bookMutation = useBookTicketsMutation();

  const maxSeats = Math.max(1, event?.seats_available ?? 1);
  const [tickets, setTickets] = useState(1);
  // Keep one idempotencyKey while retrying the same ticket count; rotate only when quantity changes.
  const [idempotencyKey, setIdempotencyKey] = useState(createIdempotencyKey);
  const [errorMessage, setErrorMessage] = useState(null);

  if (!event) return null;

  function updateQuantity(nextValue) {
    const clamped = Math.max(1, Math.min(maxSeats, nextValue));
    setTickets(clamped);
    setIdempotencyKey(createIdempotencyKey());
  }

  function handleTicketInputChange(e) {
    const parsed = Number.parseInt(e.target.value, 10);
    if (!Number.isNaN(parsed)) {
      updateQuantity(parsed);
    }
  }

  async function handleConfirm(e) {
    e.preventDefault();
    setErrorMessage(null);
    try {
      await bookMutation.mutateAsync({
        eventId: event.id,
        tickets,
        idempotencyKey,
      });
      showToast(`Booked ${tickets} ticket(s) for ${event.name}!`, "success");
      onClose();
    } catch (err) {
      setErrorMessage(err.message ?? "Could not complete booking.");
    }
  }

  return (
    <Modal isOpen={isOpen} title="Book Tickets" onClose={onClose}>
      <div className="space-y-4">
        <div className="rounded-xl bg-slate-50 p-3.5 dark:bg-slate-800/70">
          <p className="font-semibold text-slate-900 dark:text-slate-100">{event.name}</p>
          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
            {event.venue} · {formatDateTime(event.starts_at)}
          </p>
          <p className="mt-2 text-sm font-medium text-indigo-700 dark:text-indigo-300">
            {formatCurrency(event.price_cents)} per ticket · {event.seats_available} left
          </p>
        </div>

        {!isAuthenticated ? (
          <div className="space-y-4">
            <p className="text-sm text-slate-600 dark:text-slate-300">
              Please log in to reserve tickets for this event.
            </p>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={onClose}>
                Cancel
              </Button>
              <Link to="/login" onClick={onClose}>
                <Button variant="primary">Go to Log in</Button>
              </Link>
            </div>
          </div>
        ) : (
          <form onSubmit={handleConfirm} className="space-y-4">
            <div>
              <label
                htmlFor="booking-ticket-count"
                className="block text-sm font-medium text-slate-700 dark:text-slate-200"
              >
                Number of tickets
              </label>
              <div className="mt-2 flex items-center gap-3">
                <Button
                  variant="secondary"
                  size="sm"
                  aria-label="Decrease tickets"
                  disabled={tickets <= 1 || bookMutation.isPending}
                  onClick={() => updateQuantity(tickets - 1)}
                >
                  <Minus className="h-4 w-4" aria-hidden="true" />
                </Button>
                <input
                  id="booking-ticket-count"
                  aria-label="Tickets"
                  type="number"
                  min={1}
                  max={maxSeats}
                  value={tickets}
                  onChange={handleTicketInputChange}
                  className="w-20 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-center text-sm font-semibold text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                />
                <Button
                  variant="secondary"
                  size="sm"
                  aria-label="Increase tickets"
                  disabled={tickets >= maxSeats || bookMutation.isPending}
                  onClick={() => updateQuantity(tickets + 1)}
                >
                  <Plus className="h-4 w-4" aria-hidden="true" />
                </Button>
              </div>
            </div>

            <div className="flex items-center justify-between border-t border-slate-200 pt-3 dark:border-slate-800">
              <span className="text-sm text-slate-600 dark:text-slate-400">Total</span>
              <span className="text-lg font-bold text-slate-900 dark:text-white">
                {formatCurrency(event.price_cents * tickets)}
              </span>
            </div>

            {errorMessage ? (
              <p
                role="alert"
                className="text-sm font-medium text-rose-600 dark:text-rose-400"
              >
                {errorMessage}
              </p>
            ) : null}

            <div className="flex justify-end gap-2">
              <Button
                variant="secondary"
                onClick={onClose}
                disabled={bookMutation.isPending}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={bookMutation.isPending}>
                {bookMutation.isPending ? "Booking..." : "Confirm booking"}
              </Button>
            </div>
          </form>
        )}
      </div>
    </Modal>
  );
}
