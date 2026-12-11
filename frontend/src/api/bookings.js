import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "./client.js";

export function useMyBookingsQuery(isAuthenticated, { page = 1, limit = 20 } = {}) {
  return useQuery({
    queryKey: ["bookings", "me", page, limit],
    queryFn: () => apiRequest(`/api/bookings/me?page=${page}&limit=${limit}`),
    enabled: Boolean(isAuthenticated),
  });
}

export function useBookTicketsMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ eventId, tickets, idempotencyKey }) =>
      apiRequest(`/api/events/${eventId}/book`, {
        method: "POST",
        body: { tickets },
        // Idempotency-Key lets retries of the exact same booking return safely without double-charging.
        headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {},
      }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["events"] });
      queryClient.invalidateQueries({ queryKey: ["event", String(variables.eventId)] });
      queryClient.invalidateQueries({ queryKey: ["bookings", "me"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "dashboard-stats"] });
    },
  });
}

export function useCancelBookingMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (bookingId) =>
      apiRequest(`/api/bookings/${bookingId}/cancel`, {
        method: "POST",
      }),
    onMutate: async (bookingId) => {
      // Cancel in-flight booking queries and snapshot every cached page for rollback on failure.
      await queryClient.cancelQueries({ queryKey: ["bookings", "me"] });
      const previousSnapshots = queryClient.getQueriesData({
        queryKey: ["bookings", "me"],
      });
      queryClient.setQueriesData({ queryKey: ["bookings", "me"] }, (old) => {
        if (!old?.items) return old;
        return {
          ...old,
          items: old.items.map((item) =>
            item.id === bookingId ? { ...item, status: "cancelled" } : item,
          ),
        };
      });
      return { previousSnapshots };
    },
    onError: (_err, _bookingId, context) => {
      if (context?.previousSnapshots) {
        for (const [key, data] of context.previousSnapshots) {
          queryClient.setQueryData(key, data);
        }
      }
    },
    onSettled: () => {
      // Refresh bookings, public seat counts, and admin totals regardless of outcome.
      queryClient.invalidateQueries({ queryKey: ["bookings", "me"] });
      queryClient.invalidateQueries({ queryKey: ["events"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "dashboard-stats"] });
    },
  });
}
