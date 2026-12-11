import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import {
  useAddSeatsMutation,
  useDashboardStatsQuery,
  useDeleteEventMutation,
  useEventsQuery,
} from "../api/events.js";
import Badge from "../components/Badge.jsx";
import Button from "../components/Button.jsx";
import Card from "../components/Card.jsx";
import ConfirmModal from "../components/ConfirmModal.jsx";
import EmptyState from "../components/EmptyState.jsx";
import Input from "../components/Input.jsx";
import Modal from "../components/Modal.jsx";
import Pagination from "../components/Pagination.jsx";
import Skeleton from "../components/Skeleton.jsx";
import { useToast } from "../components/ToastContext.jsx";
import { formatCurrency, formatDateTime } from "../utils/format.js";

const ADMIN_PAGE_LIMIT = 20;

export default function AdminDashboardPage() {
  const { showToast } = useToast();
  const [page, setPage] = useState(1);
  const { data, isLoading } = useEventsQuery({ page, limit: ADMIN_PAGE_LIMIT });
  const { data: stats } = useDashboardStatsQuery();
  const deleteMutation = useDeleteEventMutation();
  const addSeatsMutation = useAddSeatsMutation();

  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleteError, setDeleteError] = useState(null);
  const [seatsTarget, setSeatsTarget] = useState(null);
  const [seatsCount, setSeatsCount] = useState("10");
  const [addSeatsError, setAddSeatsError] = useState(null);

  const events = data?.items ?? [];
  const totalEventsCount = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(totalEventsCount / ADMIN_PAGE_LIMIT));
  // Fall back to the paginated total only while the dedicated stats request is loading.
  const summaryCards = [
    {
      label: "Total events",
      value: stats?.total_events ?? totalEventsCount,
      valueClass: "text-slate-900 dark:text-white",
    },
    {
      label: "Seats booked",
      value: stats?.total_booked ?? 0,
      valueClass: "text-indigo-600 dark:text-indigo-400",
    },
    {
      label: "Seats available",
      value: stats?.total_available ?? 0,
      valueClass: "text-emerald-600 dark:text-emerald-400",
    },
  ];

  function openAddSeatsModal(event) {
    setAddSeatsError(null);
    setSeatsCount("10");
    setSeatsTarget(event);
  }

  function openDeleteModal(event) {
    setDeleteError(null);
    setDeleteTarget(event);
  }

  async function handleConfirmDelete() {
    if (!deleteTarget) return;
    setDeleteError(null);
    try {
      await deleteMutation.mutateAsync(deleteTarget.id);
      showToast(`Deleted "${deleteTarget.name}".`, "success");
      setDeleteTarget(null);
    } catch (err) {
      setDeleteError(err.message ?? "Could not delete event.");
    }
  }

  async function handleAddSeats(e) {
    e.preventDefault();
    if (!seatsTarget) return;
    setAddSeatsError(null);
    const parsed = Number.parseInt(seatsCount, 10);
    if (!Number.isInteger(parsed) || parsed < 1) {
      setAddSeatsError("Seats to add must be a whole number of at least 1.");
      return;
    }
    try {
      await addSeatsMutation.mutateAsync({ eventId: seatsTarget.id, seats: parsed });
      showToast(`Added ${parsed} seats to "${seatsTarget.name}".`, "success");
      setSeatsTarget(null);
    } catch (err) {
      setAddSeatsError(err.message ?? "Could not add seats.");
    }
  }

  async function handleExportAttendees(eventId, eventName) {
    try {
      const response = await fetch(`/api/admin/events/${eventId}/attendees.csv`, {
        credentials: "include",
      });
      if (!response.ok) throw new Error("Could not export attendees.");
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${eventName.replace(/[^a-z0-9]+/gi, "-").toLowerCase()}-attendees.csv`;
      link.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      showToast(err.message ?? "Could not export attendees.", "error");
    }
  }

  function renderEventsContent() {
    if (isLoading) {
      return <Skeleton className="h-64" />;
    }

    if (events.length === 0) {
      return (
        <EmptyState
          title="No upcoming events"
          description="Create your first event to start accepting ticket bookings."
          action={
            <Link to="/admin/events/new">
              <Button>Create event</Button>
            </Link>
          }
        />
      );
    }

    return (
      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] divide-y divide-slate-200 text-left text-sm dark:divide-slate-800">
            <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
              <tr>
                <th className="px-4 py-3">Event</th>
                <th className="px-4 py-3">Date &amp; Time</th>
                <th className="px-4 py-3">Price</th>
                <th className="px-4 py-3">Seats</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {events.map((ev) => (
                <tr
                  key={ev.id}
                  className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30"
                >
                  <td className="px-4 py-3">
                    <p className="font-semibold text-slate-900 dark:text-slate-100">
                      {ev.name}
                    </p>
                    <div className="mt-0.5 flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                      <span className="font-mono">{ev.event_code}</span>
                      <Badge variant="info" className="capitalize">
                        {ev.category}
                      </Badge>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-slate-600 dark:text-slate-300">
                    {formatDateTime(ev.starts_at)}
                  </td>
                  <td className="px-4 py-3 font-medium text-slate-900 dark:text-slate-100">
                    {formatCurrency(ev.price_cents)}
                  </td>
                  <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                    {ev.seats_available} / {ev.total_seats}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex justify-end gap-2">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => handleExportAttendees(ev.id, ev.name)}
                      >
                        CSV
                      </Button>
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => openAddSeatsModal(ev)}
                      >
                        Add seats
                      </Button>
                      <Link to={`/admin/events/${ev.id}`}>
                        <Button variant="ghost" size="sm">
                          Edit
                        </Button>
                      </Link>
                      <Button
                        variant="danger"
                        size="sm"
                        onClick={() => openDeleteModal(ev)}
                      >
                        Delete
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Pagination
          page={page}
          totalPages={totalPages}
          total={totalEventsCount}
          itemLabel="events"
          className="px-4 pb-4"
          onPageChange={setPage}
        />
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
            Admin Studio
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Create, edit, delete events, and manage seat inventory.
          </p>
        </div>
        <Link to="/admin/events/new">
          <Button variant="primary">
            <Plus className="h-4 w-4" aria-hidden="true" />
            Create event
          </Button>
        </Link>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        {summaryCards.map((card) => (
          <Card key={card.label} className="p-4">
            <p className="text-xs font-medium uppercase text-slate-500 dark:text-slate-400">
              {card.label}
            </p>
            <p className={`mt-1 text-2xl font-bold ${card.valueClass}`}>{card.value}</p>
          </Card>
        ))}
      </div>

      {renderEventsContent()}

      <Modal
        isOpen={Boolean(seatsTarget)}
        title="Add seats"
        onClose={() => setSeatsTarget(null)}
      >
        <form onSubmit={handleAddSeats} className="space-y-4">
          <p className="text-sm text-slate-600 dark:text-slate-300">
            Add capacity to <span className="font-semibold">{seatsTarget?.name}</span>.
          </p>
          <Input
            label="Seats to add"
            type="number"
            min="1"
            value={seatsCount}
            onChange={(e) => setSeatsCount(e.target.value)}
          />
          {addSeatsError ? (
            <p
              role="alert"
              className="text-sm font-medium text-rose-600 dark:text-rose-400"
            >
              {addSeatsError}
            </p>
          ) : null}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setSeatsTarget(null)}>
              Cancel
            </Button>
            <Button type="submit" disabled={addSeatsMutation.isPending}>
              {addSeatsMutation.isPending ? "Saving..." : "Save seats"}
            </Button>
          </div>
        </form>
      </Modal>

      <ConfirmModal
        isOpen={Boolean(deleteTarget)}
        title="Delete event"
        error={deleteError}
        confirmLabel="Confirm delete"
        pendingLabel="Deleting..."
        isPending={deleteMutation.isPending}
        onConfirm={handleConfirmDelete}
        onClose={() => setDeleteTarget(null)}
      >
        Delete <span className="font-semibold">{deleteTarget?.name}</span>? Events with
        confirmed bookings cannot be deleted.
      </ConfirmModal>
    </div>
  );
}
