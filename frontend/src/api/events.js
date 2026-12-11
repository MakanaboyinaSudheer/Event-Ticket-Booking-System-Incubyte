import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { apiRequest } from "./client.js";

function buildEventsEndpoint(filters) {
  const filterParams = new URLSearchParams();
  if (filters.name?.trim()) filterParams.set("name", filters.name.trim());
  if (filters.venue?.trim()) filterParams.set("venue", filters.venue.trim());
  if (filters.category) filterParams.set("category", filters.category);
  if (filters.from) filterParams.set("from", filters.from);
  if (filters.to) filterParams.set("to", filters.to);
  if (filters.min_price !== undefined && filters.min_price !== "") {
    filterParams.set("min_price", String(filters.min_price));
  }
  if (filters.max_price !== undefined && filters.max_price !== "") {
    filterParams.set("max_price", String(filters.max_price));
  }

  // Use /api/events/search only when at least one search filter is active.
  const basePath = filterParams.size > 0 ? "/api/events/search" : "/api/events";
  if (filters.page) filterParams.set("page", String(filters.page));
  if (filters.limit) filterParams.set("limit", String(filters.limit));
  return `${basePath}?${filterParams.toString()}`;
}

function invalidateEventCaches(queryClient, eventId = null) {
  queryClient.invalidateQueries({ queryKey: ["events"] });
  queryClient.invalidateQueries({ queryKey: ["admin", "dashboard-stats"] });
  if (eventId !== null && eventId !== undefined) {
    queryClient.invalidateQueries({ queryKey: ["event", String(eventId)] });
  }
}

export function useEventsQuery(filters = { page: 1, limit: 12 }) {
  const endpoint = buildEventsEndpoint(filters);

  return useQuery({
    queryKey: ["events", filters],
    queryFn: () => apiRequest(endpoint),
    // Keep the previous page visible while fetching next page or typed search results.
    placeholderData: keepPreviousData,
  });
}

export function useEventQuery(eventId) {
  return useQuery({
    queryKey: ["event", String(eventId)],
    queryFn: () => apiRequest(`/api/events/${eventId}`),
    enabled: Boolean(eventId),
  });
}

export function useDashboardStatsQuery(enabled = true) {
  return useQuery({
    queryKey: ["admin", "dashboard-stats"],
    queryFn: () => apiRequest("/api/admin/dashboard/stats"),
    enabled,
  });
}

export function useCreateEventMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload) => apiRequest("/api/events", { method: "POST", body: payload }),
    onSuccess: () => invalidateEventCaches(queryClient),
  });
}

export function useUpdateEventMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ eventId, payload }) =>
      apiRequest(`/api/events/${eventId}`, { method: "PUT", body: payload }),
    onSuccess: (_data, variables) =>
      invalidateEventCaches(queryClient, variables.eventId),
  });
}

export function useDeleteEventMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (eventId) => apiRequest(`/api/events/${eventId}`, { method: "DELETE" }),
    onSuccess: () => invalidateEventCaches(queryClient),
  });
}

export function useAddSeatsMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ eventId, seats }) =>
      apiRequest(`/api/events/${eventId}/add-seats`, {
        method: "POST",
        body: { seats },
      }),
    onSuccess: (_data, variables) =>
      invalidateEventCaches(queryClient, variables.eventId),
  });
}

export async function listTicketTypes(eventId) {
  return apiRequest(`/api/events/${eventId}/ticket-types`);
}

export async function createTicketType(eventId, payload) {
  return apiRequest(`/api/events/${eventId}/ticket-types`, {
    method: "POST",
    body: payload,
  });
}
