import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { QRCodeSVG } from "qrcode.react";
import { listBookingTickets } from "../api/ticketing.js";
import Button from "../components/Button.jsx";
import Card from "../components/Card.jsx";
import EmptyState from "../components/EmptyState.jsx";
import Skeleton from "../components/Skeleton.jsx";

export default function MyTicketsPage() {
  const { bookingId } = useParams();
  const [tickets, setTickets] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    listBookingTickets(bookingId)
      .then((items) => {
        if (!cancelled) setTickets(items);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message ?? "Could not load tickets.");
      });
    return () => {
      cancelled = true;
    };
  }, [bookingId]);

  if (error) {
    return <EmptyState title="Could not load tickets" description={error} />;
  }
  if (tickets === null) {
    return <Skeleton className="h-64" />;
  }
  if (tickets.length === 0) {
    return (
      <EmptyState
        title="No tickets issued"
        description="Tickets appear after a verified booking confirmation."
        action={
          <Link to="/bookings">
            <Button variant="secondary">Back to bookings</Button>
          </Link>
        }
      />
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">My Tickets</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Present the ticket reference at event entry.
        </p>
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {tickets.map((ticket) => (
          <Card key={ticket.public_id} className="p-5">
            <p className="text-xs font-semibold uppercase text-indigo-600 dark:text-indigo-400">
              {ticket.ticket_type_name}
            </p>
            <p className="mt-2 font-mono text-lg font-bold text-slate-900 dark:text-white">
              {ticket.public_id}
            </p>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
              Status: {ticket.status}
            </p>
            {ticket.checked_in_at ? (
              <p className="mt-1 text-sm text-emerald-600">Checked in</p>
            ) : null}
            <div className="mt-4 flex justify-center rounded-lg bg-white p-3">
              <QRCodeSVG
                value={ticket.public_id}
                size={180}
                level="M"
                aria-label={`QR code for ${ticket.public_id}`}
              />
            </div>
            <Button
              variant="secondary"
              size="sm"
              className="mt-4 w-full"
              onClick={() => window.print()}
            >
              Print ticket
            </Button>
          </Card>
        ))}
      </div>
      <Link to="/bookings">
        <Button variant="secondary">Back to bookings</Button>
      </Link>
    </div>
  );
}
