import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, setCsrfToken } from "../client";
import type { components } from "../schema";

type Me = components["schemas"]["Me"];

const ME_KEY = ["me"];

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`request failed with status ${status}`);
  }
}

export function useMe() {
  return useQuery({
    queryKey: ME_KEY,
    retry: false,
    queryFn: async (): Promise<Me | null> => {
      const { data, response } = await api.GET("/api/v1/me");
      if (response.status === 401) return null;
      if (!data) throw new ApiError(response.status);
      setCsrfToken(data.csrf_token);
      return data;
    },
  });
}

export function useRequestCode() {
  return useMutation({
    mutationFn: async (phone: string) => {
      const { response } = await api.POST("/api/v1/auth/request-code", {
        body: { phone },
      });
      if (!response.ok) throw new ApiError(response.status);
    },
  });
}

export function useVerifyCode() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { phone: string; code: string }) => {
      const { data, response } = await api.POST("/api/v1/auth/verify", {
        body,
      });
      if (!data) throw new ApiError(response.status);
      return data;
    },
    onSuccess: (me) => {
      setCsrfToken(me.csrf_token);
      queryClient.setQueryData(ME_KEY, me);
    },
  });
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const { response } = await api.POST("/api/v1/auth/logout");
      // 401 means the session is already gone.
      if (!response.ok && response.status !== 401) {
        throw new ApiError(response.status);
      }
    },
    onSuccess: () => {
      queryClient.setQueryData(ME_KEY, null);
      queryClient.removeQueries({
        predicate: (query) => query.queryKey[0] !== ME_KEY[0],
      });
    },
  });
}
