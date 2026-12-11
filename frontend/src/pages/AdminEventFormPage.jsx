import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import {
  createTicketType,
  listTicketTypes,
  useCreateEventMutation,
  useEventQuery,
  useUpdateEventMutation,
} from "../api/events.js";
import Button from "../components/Button.jsx";
import Card from "../components/Card.jsx";
import Input from "../components/Input.jsx";
import Skeleton from "../components/Skeleton.jsx";
import { useToast } from "../components/ToastContext.jsx";
import {
  EVENT_CATEGORIES,
  dollarsToCents,
  formatCurrency,
  fromDatetimeLocalValue,
  toDatetimeLocalValue,
} from "../utils/format.js";

export default function AdminEventFormPage() {
  const { id } = useParams();
  const isEditing = Boolean(id);
  const navigate = useNavigate();
  const { showToast } = useToast();

  const { data: existingEvent, isLoading } = useEventQuery(id);
  const createMutation = useCreateEventMutation();
  const updateMutation = useUpdateEventMutation();
  const [serverError, setServerError] = useState(null);
  const [ticketTypes, setTicketTypes] = useState([]);
  const [ticketTypeName, setTicketTypeName] = useState("");
  const [ticketTypePrice, setTicketTypePrice] = useState("");
  const [ticketTypeCapacity, setTicketTypeCapacity] = useState("");
  const [ticketTypeError, setTicketTypeError] = useState(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm({
    defaultValues: {
      event_code: "",
      name: "",
      venue: "",
      category: "concert",
      starts_at_local: "",
      price_dollars: "",
      total_seats: "",
    },
  });

  useEffect(() => {
    // Hydrate editable fields once the fetched event arrives when editing an existing event.
    if (isEditing && existingEvent) {
      reset({
        event_code: existingEvent.event_code,
        name: existingEvent.name,
        venue: existingEvent.venue,
        category: existingEvent.category,
        starts_at_local: toDatetimeLocalValue(existingEvent.starts_at),
        price_dollars: (existingEvent.price_cents / 100).toFixed(2),
        total_seats: String(existingEvent.total_seats),
      });
    }
  }, [isEditing, existingEvent, reset]);

  useEffect(() => {
    if (!isEditing || !id) return undefined;
    let cancelled = false;
    listTicketTypes(id)
      .then((items) => {
        if (!cancelled) setTicketTypes(items);
      })
      .catch(() => {
        if (!cancelled) setTicketTypes([]);
      });
    return () => {
      cancelled = true;
    };
  }, [isEditing, id]);

  if (isEditing && isLoading) {
    return <Skeleton className="h-80" />;
  }

  async function onSubmit(values) {
    setServerError(null);
    const payload = {
      event_code: values.event_code.trim(),
      name: values.name.trim(),
      venue: values.venue.trim(),
      category: values.category,
      starts_at: fromDatetimeLocalValue(values.starts_at_local),
      price_cents: dollarsToCents(values.price_dollars),
      total_seats: Number.parseInt(values.total_seats, 10),
    };

    try {
      if (isEditing) {
        await updateMutation.mutateAsync({ eventId: id, payload });
        showToast("Event updated.", "success");
      } else {
        await createMutation.mutateAsync(payload);
        showToast("Event created.", "success");
      }
      navigate("/admin");
    } catch (err) {
      setServerError(err.message ?? "Could not save event.");
    }
  }

  async function handleCreateTicketType(event) {
    event.preventDefault();
    setTicketTypeError(null);
    const priceCents = dollarsToCents(ticketTypePrice);
    const capacity = Number.parseInt(ticketTypeCapacity, 10);
    if (!ticketTypeName.trim()) {
      setTicketTypeError("Ticket type name is required.");
      return;
    }
    if (!Number.isInteger(priceCents) || priceCents <= 0) {
      setTicketTypeError("Ticket price must be greater than zero.");
      return;
    }
    if (!Number.isInteger(capacity) || capacity < 0) {
      setTicketTypeError("Ticket capacity must be zero or more.");
      return;
    }
    try {
      const created = await createTicketType(id, {
        name: ticketTypeName.trim(),
        description: null,
        price_cents: priceCents,
        currency: "USD",
        total_capacity: capacity,
        sales_starts_at: null,
        sales_ends_at: null,
        is_active: true,
      });
      setTicketTypes((prev) => [...prev, created]);
      setTicketTypeName("");
      setTicketTypePrice("");
      setTicketTypeCapacity("");
      showToast("Ticket type created.", "success");
    } catch (err) {
      setTicketTypeError(err.message ?? "Could not create ticket type.");
    }
  }

  const isPending = createMutation.isPending || updateMutation.isPending;
  let submitLabel = isEditing ? "Save changes" : "Create event";
  if (isPending) {
    submitLabel = "Saving...";
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <Link
        to="/admin"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        Back to Admin Studio
      </Link>

      <Card className="p-6 sm:p-8">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
          {isEditing ? "Edit event" : "Create event"}
        </h1>

        {serverError ? (
          <div
            role="alert"
            className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm font-medium text-rose-800 dark:border-rose-800 dark:bg-rose-950 dark:text-rose-200"
          >
            {serverError}
          </div>
        ) : null}

        <form onSubmit={handleSubmit(onSubmit)} noValidate className="mt-6 space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Input
              label="Event code"
              placeholder="CON-2026"
              error={errors.event_code?.message}
              {...register("event_code", { required: "Event code is required." })}
            />
            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="event-category"
                className="text-sm font-medium text-slate-700 dark:text-slate-200"
              >
                Category
              </label>
              <select
                id="event-category"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                {...register("category", { required: "Category is required." })}
              >
                {EVENT_CATEGORIES.map((cat) => (
                  <option key={cat.value} value={cat.value}>
                    {cat.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <Input
            label="Event name"
            placeholder="Midnight Jazz Sessions"
            error={errors.name?.message}
            {...register("name", { required: "Event name is required." })}
          />
          <Input
            label="Venue"
            placeholder="Grand Symphony Hall"
            error={errors.venue?.message}
            {...register("venue", { required: "Venue is required." })}
          />

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <Input
              label="Starts at (local time)"
              type="datetime-local"
              error={errors.starts_at_local?.message}
              {...register("starts_at_local", {
                required: "Start date and time is required.",
              })}
            />
            <Input
              label="Ticket price ($)"
              type="number"
              step="0.01"
              min="0.01"
              placeholder="45.00"
              error={errors.price_dollars?.message}
              {...register("price_dollars", {
                required: "Ticket price is required.",
                validate: (val) => Number(val) > 0 || "Price must be greater than $0.00.",
              })}
            />
            <Input
              label="Total seats"
              type="number"
              min="0"
              step="1"
              placeholder="100"
              error={errors.total_seats?.message}
              {...register("total_seats", {
                required: "Total seats is required.",
                validate: (val) =>
                  (Number.isInteger(Number(val)) && Number(val) >= 0) ||
                  "Total seats must be 0 or more.",
              })}
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Link to="/admin">
              <Button variant="secondary">Cancel</Button>
            </Link>
            <Button type="submit" disabled={isPending}>
              {submitLabel}
            </Button>
          </div>
        </form>
        {isEditing ? (
          <section className="mt-8 border-t border-slate-200 pt-6 dark:border-slate-800">
            <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
              Ticket types
            </h2>
            {ticketTypes.length > 0 ? (
              <ul className="mt-3 space-y-2">
                {ticketTypes.map((type) => (
                  <li
                    key={type.id}
                    className="flex justify-between rounded-lg bg-slate-50 px-3 py-2 text-sm dark:bg-slate-800"
                  >
                    <span className="font-medium">{type.name}</span>
                    <span>
                      {formatCurrency(type.price_cents)} · {type.available_quantity}/
                      {type.total_capacity} available
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-sm text-slate-500">No ticket types configured.</p>
            )}
            <form
              onSubmit={handleCreateTicketType}
              className="mt-4 grid gap-3 sm:grid-cols-3"
            >
              <Input
                label="Ticket type name"
                value={ticketTypeName}
                onChange={(e) => setTicketTypeName(e.target.value)}
              />
              <Input
                label="Price ($)"
                type="number"
                min="0.01"
                step="0.01"
                value={ticketTypePrice}
                onChange={(e) => setTicketTypePrice(e.target.value)}
              />
              <Input
                label="Capacity"
                type="number"
                min="0"
                step="1"
                value={ticketTypeCapacity}
                onChange={(e) => setTicketTypeCapacity(e.target.value)}
              />
              {ticketTypeError ? (
                <p
                  role="alert"
                  className="text-sm font-medium text-rose-600 sm:col-span-3"
                >
                  {ticketTypeError}
                </p>
              ) : null}
              <div className="sm:col-span-3">
                <Button type="submit" size="sm">
                  Add ticket type
                </Button>
              </div>
            </form>
          </section>
        ) : null}
      </Card>
    </div>
  );
}
