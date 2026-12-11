import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Minus, Plus } from "lucide-react";
import { listTicketTypes } from "../api/events.js";
import {
  confirmTestPayment,
  createReservation,
  createTestPaymentOrder,
  releaseReservation,
} from "../api/ticketing.js";
import { useAuth } from "../auth/AuthContext.jsx";
import { formatCurrency, formatDateTime } from "../utils/format.js";
import Button from "./Button.jsx";
import Modal from "./Modal.jsx";
import { useToast } from "./ToastContext.jsx";

export default function BookingModal({ event, isOpen, onClose }) {
  const { isAuthenticated } = useAuth();
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const [ticketTypes, setTicketTypes] = useState([]);
  const [selectedTypeId, setSelectedTypeId] = useState("");
  const [tickets, setTickets] = useState(1);
  const [hold, setHold] = useState(null);
  const [paymentOrder, setPaymentOrder] = useState(null);
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [pending, setPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState(null);

  useEffect(() => {
    let cancelled = false;
    listTicketTypes(event.id)
      .then((items) => {
        if (!cancelled) setTicketTypes(items.filter((item) => item.is_active));
      })
      .catch(() => {
        if (!cancelled) setTicketTypes([]);
      });
    return () => {
      cancelled = true;
    };
  }, [event.id]);

  useEffect(() => {
    if (!hold) {
      return undefined;
    }
    function updateCountdown() {
      const remaining = Math.max(
        0,
        Math.ceil((new Date(hold.expires_at).getTime() - Date.now()) / 1000),
      );
      setSecondsLeft(remaining);
      if (remaining === 0) {
        setErrorMessage("Your reservation expired. Please reserve tickets again.");
      }
    }
    updateCountdown();
    const interval = window.setInterval(updateCountdown, 1000);
    return () => window.clearInterval(interval);
  }, [hold]);

  const selectedType = ticketTypes.find(
    (item) => String(item.id) === String(selectedTypeId),
  );
  const unitPriceCents = selectedType?.price_cents ?? event.price_cents;
  const maxSeats = selectedType
    ? Math.max(1, selectedType.available_quantity)
    : Math.max(1, event.seats_available);

  function updateQuantity(nextValue) {
    setTickets(Math.max(1, Math.min(maxSeats, nextValue)));
  }

  async function handleClose() {
    if (hold?.status === "held") {
      try {
        await releaseReservation(hold.public_id);
      } catch {
        // Expiry or an already-released hold requires no user-visible rollback.
      }
    }
    onClose();
  }

  async function handleReserve(e) {
    e.preventDefault();
    setPending(true);
    setErrorMessage(null);
    try {
      const reservation = await createReservation({
        eventId: event.id,
        ticketTypeId: selectedType?.id ?? null,
        quantity: tickets,
        ttlSeconds: 600,
      });
      setHold(reservation);
      const order = await createTestPaymentOrder(reservation.public_id);
      setPaymentOrder(order);
    } catch (err) {
      setErrorMessage(err.message ?? "Could not reserve tickets.");
    } finally {
      setPending(false);
    }
  }

  async function handleTestPayment() {
    if (!hold) return;
    setPending(true);
    setErrorMessage(null);
    try {
      const result = await confirmTestPayment(
        hold.public_id,
        `test-payment-${crypto.randomUUID?.() ?? Date.now()}`,
      );
      showToast(`Booked ${tickets} ticket(s) for ${event.name}!`, "success");
      setHold({ ...hold, status: "confirmed" });
      setPaymentOrder(null);
      queryClient.invalidateQueries({ queryKey: ["events"] });
      queryClient.invalidateQueries({ queryKey: ["event", String(event.id)] });
      queryClient.invalidateQueries({ queryKey: ["bookings", "me"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "dashboard-stats"] });
      onClose();
      if (result.booking_id) {
        window.dispatchEvent(
          new CustomEvent("ticket-booking-confirmed", {
            detail: { bookingId: result.booking_id },
          }),
        );
      }
    } catch (err) {
      setErrorMessage(err.message ?? "Could not complete test checkout.");
    } finally {
      setPending(false);
    }
  }

  return (
    <Modal isOpen={isOpen} title="Book Tickets" onClose={handleClose}>
      <div className="space-y-4">
        <div className="rounded-xl bg-slate-50 p-3.5 dark:bg-slate-800/70">
          <p className="font-semibold text-slate-900 dark:text-slate-100">{event.name}</p>
          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
            {event.venue} · {formatDateTime(event.starts_at)}
          </p>
        </div>

        {!isAuthenticated ? (
          <div className="space-y-4">
            <p className="text-sm text-slate-600 dark:text-slate-300">
              Please log in to reserve tickets for this event.
            </p>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={handleClose}>
                Cancel
              </Button>
              <Link to="/login" onClick={handleClose}>
                <Button variant="primary">Go to Log in</Button>
              </Link>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            {ticketTypes.length > 0 ? (
              <div className="space-y-1.5">
                <label
                  htmlFor="ticket-type"
                  className="text-sm font-medium text-slate-700 dark:text-slate-200"
                >
                  Ticket type
                </label>
                <select
                  id="ticket-type"
                  value={selectedTypeId}
                  onChange={(e) => {
                    setSelectedTypeId(e.target.value);
                    setTickets(1);
                  }}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
                >
                  <option value="">General Admission</option>
                  {ticketTypes.map((type) => (
                    <option key={type.id} value={type.id}>
                      {type.name} — {formatCurrency(type.price_cents)} ·{" "}
                      {type.available_quantity} left
                    </option>
                  ))}
                </select>
              </div>
            ) : null}

            {!hold ? (
              <form onSubmit={handleReserve} className="space-y-4">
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
                      disabled={tickets <= 1 || pending}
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
                      onChange={(e) =>
                        updateQuantity(Number.parseInt(e.target.value, 10) || 1)
                      }
                      className="w-20 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-center text-sm font-semibold"
                    />
                    <Button
                      variant="secondary"
                      size="sm"
                      aria-label="Increase tickets"
                      disabled={tickets >= maxSeats || pending}
                      onClick={() => updateQuantity(tickets + 1)}
                    >
                      <Plus className="h-4 w-4" aria-hidden="true" />
                    </Button>
                  </div>
                </div>
                <div className="flex items-center justify-between border-t border-slate-200 pt-3">
                  <span className="text-sm text-slate-600">Total</span>
                  <span className="text-lg font-bold">
                    {formatCurrency(unitPriceCents * tickets)}
                  </span>
                </div>
                {errorMessage ? (
                  <p role="alert" className="text-sm font-medium text-rose-600">
                    {errorMessage}
                  </p>
                ) : null}
                <div className="flex justify-end gap-2">
                  <Button variant="secondary" onClick={handleClose} disabled={pending}>
                    Cancel
                  </Button>
                  <Button type="submit" disabled={pending}>
                    {pending ? "Reserving..." : "Reserve tickets"}
                  </Button>
                </div>
              </form>
            ) : (
              <div className="space-y-4">
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm">
                  Reservation held for{" "}
                  <strong>
                    {Math.floor(secondsLeft / 60)}:
                    {(secondsLeft % 60).toString().padStart(2, "0")}
                  </strong>
                  .
                </div>
                {paymentOrder ? (
                  <p className="text-sm text-slate-600">
                    Test checkout order {paymentOrder.provider_order_id}. No real money is
                    charged.
                  </p>
                ) : null}
                {errorMessage ? (
                  <p role="alert" className="text-sm font-medium text-rose-600">
                    {errorMessage}
                  </p>
                ) : null}
                <div className="flex justify-end gap-2">
                  <Button variant="secondary" onClick={handleClose} disabled={pending}>
                    Cancel
                  </Button>
                  <Button
                    type="button"
                    onClick={handleTestPayment}
                    disabled={pending || secondsLeft === 0}
                  >
                    {pending ? "Confirming..." : "Confirm test payment"}
                  </Button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </Modal>
  );
}
