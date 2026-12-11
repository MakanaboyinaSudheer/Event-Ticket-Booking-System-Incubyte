import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { apiRequest } from "./client.js";

function buildSearchParams(filters) {
  const params = new URLSearchParams();
  if (filters.page) params.set("page", String(filters.page));
  if (filters.limit) params.set("limit", String(filters.limit));
  if (filters.name?.trim()) params.set("name", filters.name.trim());
  if (filters.venue?.trim()) params.set("venue", filters.venue.trim());
  if (filters.category) params.set("category", filters.category);
  if (filters.from) params.set("from", filters.from);
  if (filters.to) params.set("to", filters.to);
  if (filters.min_price !== undefined && filters.min_price !== "") {
    params.set("min_price", String(filters.min_price));
  }
  if (filters.max_price !== undefined && filters.max_price !== "") {
    params.set("max_price", String(filters.max_price));
  }
  return params.toString();
}

function hasActiveFilters(filters) {
  return Boolean(
    filters.name?.trim() ||
    filters.venue?.trim() ||
    filters.category ||
    filters.from ||
    filters.to ||
    (filters.min_price !== undefined && filters.min_price !== "") ||
    (filters.max_price !== undefined && filters.max_price !== ""),
  );
}

export function useEventsQuery(filters = { page: 1, limit: 12 }) {
  const useSearch = hasActiveFilters(filters);
  const queryString = buildSearchParams(filters);
  const endpoint = useSearch
    ? `/api/events/search?${queryString}`
    : `/api/events?${queryString}`;

  return useQuery({
    queryKey: ["events", filters],
    queryFn: () => apiRequest(endpoint),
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
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["events"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "dashboard-stats"] });
    },
  });
}

export function useUpdateEventMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ eventId, payload }) =>
      apiRequest(`/api/events/${eventId}`, { method: "PUT", body: payload }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["events"] });
      queryClient.invalidateQueries({ queryKey: ["event", String(variables.eventId)] });
      queryClient.invalidateQueries({ queryKey: ["admin", "dashboard-stats"] });
    },
  });
}

export function useDeleteEventMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (eventId) => apiRequest(`/api/events/${eventId}`, { method: "DELETE" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["events"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "dashboard-stats"] });
    },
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
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["events"] });
      queryClient.invalidateQueries({ queryKey: ["event", String(variables.eventId)] });
      queryClient.invalidateQueries({ queryKey: ["admin", "dashboard-stats"] });
    },
  });
}
