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
  const [seatsTarget, setSeatsTarget] = useState(null);
  const [seatsCount, setSeatsCount] = useState("10");
  const [modalError, setModalError] = useState(null);

  const events = data?.items ?? [];
  const totalEventsCount = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(totalEventsCount / ADMIN_PAGE_LIMIT));
  const totalEventsStat = stats?.total_events ?? totalEventsCount;
  const totalBooked = stats?.total_booked ?? 0;
  const totalAvailable = stats?.total_available ?? 0;

  async function handleConfirmDelete() {
    if (!deleteTarget) return;
    setModalError(null);
    try {
      await deleteMutation.mutateAsync(deleteTarget.id);
      showToast(`Deleted "${deleteTarget.name}".`, "success");
      setDeleteTarget(null);
    } catch (err) {
      setModalError(err.message ?? "Could not delete event.");
    }
  }

  async function handleAddSeats(e) {
    e.preventDefault();
    if (!seatsTarget) return;
    setModalError(null);
    const parsed = Number.parseInt(seatsCount, 10);
    if (!Number.isInteger(parsed) || parsed < 1) {
      setModalError("Seats to add must be a whole number of at least 1.");
      return;
    }
    try {
      await addSeatsMutation.mutateAsync({ eventId: seatsTarget.id, seats: parsed });
      showToast(`Added ${parsed} seats to "${seatsTarget.name}".`, "success");
      setSeatsTarget(null);
    } catch (err) {
      setModalError(err.message ?? "Could not add seats.");
    }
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
        <Card className="p-4">
          <p className="text-xs font-medium uppercase text-slate-500 dark:text-slate-400">
            Total events
          </p>
          <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">
            {totalEventsStat}
          </p>
        </Card>
        <Card className="p-4">
          <p className="text-xs font-medium uppercase text-slate-500 dark:text-slate-400">
            Seats booked
          </p>
          <p className="mt-1 text-2xl font-bold text-indigo-600 dark:text-indigo-400">
            {totalBooked}
          </p>
        </Card>
        <Card className="p-4">
          <p className="text-xs font-medium uppercase text-slate-500 dark:text-slate-400">
            Seats available
          </p>
          <p className="mt-1 text-2xl font-bold text-emerald-600 dark:text-emerald-400">
            {totalAvailable}
          </p>
        </Card>
      </div>

      {isLoading ? (
        <Skeleton className="h-64" />
      ) : events.length === 0 ? (
        <EmptyState
          title="No upcoming events"
          description="Create your first event to start accepting ticket bookings."
          action={
            <Link to="/admin/events/new">
              <Button>Create event</Button>
            </Link>
          }
        />
      ) : (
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
                          onClick={() => {
                            setModalError(null);
                            setSeatsCount("10");
                            setSeatsTarget(ev);
                          }}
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
                          onClick={() => {
                            setModalError(null);
                            setDeleteTarget(ev);
                          }}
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
          {totalPages > 1 ? (
            <div className="px-4 pb-4">
              <Pagination
                page={page}
                totalPages={totalPages}
                total={totalEventsCount}
                itemLabel="events"
                onPageChange={setPage}
              />
            </div>
          ) : null}
        </Card>
      )}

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
          {modalError ? (
            <p
              role="alert"
              className="text-sm font-medium text-rose-600 dark:text-rose-400"
            >
              {modalError}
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
        error={modalError}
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
