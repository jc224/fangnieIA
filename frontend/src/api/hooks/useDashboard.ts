import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../client";
import type { components } from "../schema";
import { failure } from "./useContent";

export type Kpis = components["schemas"]["Kpis"];
export type Period = components["schemas"]["Period"];
export type Activity = components["schemas"]["ActivityOut"];
export type ChatMessage = components["schemas"]["ChatMessage"];
export type ChatReply = components["schemas"]["ChatReply"];

const REFRESH_MS = 30_000;

export function useKpis(days: Period) {
  return useQuery({
    queryKey: ["dashboard", "kpis", days],
    refetchInterval: REFRESH_MS,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/dashboard/kpis", {
        params: { query: { days } },
      });
      if (!data) throw failure(error);
      return data;
    },
  });
}

export function useActivity() {
  return useQuery({
    queryKey: ["dashboard", "activity"],
    refetchInterval: REFRESH_MS,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/dashboard/activity");
      if (!data) throw failure(error);
      return data;
    },
  });
}

export function useChat() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (messages: ChatMessage[]) => {
      const { data, error } = await api.POST("/api/v1/chat", {
        body: { messages },
      });
      if (!data) throw failure(error);
      return data;
    },
    // The assistant may have noted a task.
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
        queryClient.invalidateQueries({ queryKey: ["tasks"] }),
      ]),
  });
}
