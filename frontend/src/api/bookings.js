import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "./client.js";

export function useMyBookingsQuery(token, { page = 1, limit = 20 } = {}) {
  return useQuery({
    queryKey: ["bookings", "me", page, limit],
    queryFn: () => apiRequest(`/api/bookings/me?page=${page}&limit=${limit}`, { token }),
    enabled: Boolean(token),
  });
}

export function useBookTicketsMutation(token) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ eventId, tickets, idempotencyKey }) =>
      apiRequest(`/api/events/${eventId}/book`, {
        method: "POST",
        body: { tickets },
        token,
        headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {},
      }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["events"] });
      queryClient.invalidateQueries({ queryKey: ["event", String(variables.eventId)] });
      queryClient.invalidateQueries({ queryKey: ["bookings", "me"] });
    },
  });
}

export function useCancelBookingMutation(token) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (bookingId) =>
      apiRequest(`/api/bookings/${bookingId}/cancel`, {
        method: "POST",
        token,
      }),
    onMutate: async (bookingId) => {
      await queryClient.cancelQueries({ queryKey: ["bookings", "me"] });
      const previous = queryClient.getQueriesData({ queryKey: ["bookings", "me"] });
      queryClient.setQueriesData({ queryKey: ["bookings", "me"] }, (old) => {
        if (!old?.items) return old;
        return {
          ...old,
          items: old.items.map((item) =>
            item.id === bookingId ? { ...item, status: "cancelled" } : item,
          ),
        };
      });
      return { previous };
    },
    onError: (_err, _bookingId, context) => {
      if (context?.previous) {
        for (const [key, data] of context.previous) {
          queryClient.setQueryData(key, data);
        }
      }
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["bookings", "me"] });
      queryClient.invalidateQueries({ queryKey: ["events"] });
    },
  });
}
