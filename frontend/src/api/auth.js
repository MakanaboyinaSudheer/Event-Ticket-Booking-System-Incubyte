import { useMutation } from "@tanstack/react-query";
import { apiRequest } from "./client.js";

export function useLoginMutation() {
  return useMutation({
    mutationFn: ({ email, password }) =>
      apiRequest("/api/auth/login", {
        method: "POST",
        body: { email, password },
        skipUnauthorizedHook: true,
      }),
  });
}

export function useRegisterMutation() {
  return useMutation({
    mutationFn: ({ name, email, password }) =>
      apiRequest("/api/auth/register", {
        method: "POST",
        body: { name, email, password },
        skipUnauthorizedHook: true,
      }),
  });
}
