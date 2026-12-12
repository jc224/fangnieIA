import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../client";
import type { components } from "../schema";
import { failure } from "./useContent";

export type Task = components["schemas"]["TaskOut"];

export function useTasks() {
  return useQuery({
    queryKey: ["tasks"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/tasks");
      if (!data) throw failure(error);
      return data;
    },
  });
}

export function useCreateTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: components["schemas"]["TaskIn"]) => {
      const { data, error } = await api.POST("/api/v1/tasks", { body });
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["tasks"] }),
  });
}

export function useCompleteTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { response, error } = await api.POST(
        "/api/v1/tasks/{task_id}/done",
        { params: { path: { task_id: id } } },
      );
      if (!response.ok) throw failure(error);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["tasks"] }),
  });
}
