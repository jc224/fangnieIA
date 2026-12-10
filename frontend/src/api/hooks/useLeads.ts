import { useQuery } from "@tanstack/react-query";
import { api } from "../client";
import type { components } from "../schema";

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
