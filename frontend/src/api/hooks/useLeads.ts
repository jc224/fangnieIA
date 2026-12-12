import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../client";
import type { components } from "../schema";
import { failure } from "./useContent";

export type Lead = components["schemas"]["LeadOut"];

export function useLeads() {
  return useQuery({
    queryKey: ["leads"],
    queryFn: async () => {
      const { data } = await api.GET("/api/v1/leads");
      if (!data) throw new Error("leads request failed");
      return data;
    },
  });
}

export function useMoveLead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      action,
    }: {
      id: string;
      action: components["schemas"]["LeadMove"]["action"];
    }) => {
      const { response, error } = await api.POST(
        "/api/v1/leads/{lead_id}/move",
        { params: { path: { lead_id: id } }, body: { action } },
      );
      if (!response.ok) throw failure(error);
    },
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["leads"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      ]),
  });
}
