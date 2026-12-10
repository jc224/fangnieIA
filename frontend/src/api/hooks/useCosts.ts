import { useQuery } from "@tanstack/react-query";
import { api } from "../client";
import type { components } from "../schema";

export type TenantCost = components["schemas"]["TenantCost"];
export type CostLine = components["schemas"]["CostLine"];

export function useCosts() {
  return useQuery({
    queryKey: ["costs"],
    queryFn: async () => {
      const { data } = await api.GET("/api/v1/admin/costs");
      if (!data) throw new Error("costs request failed");
      return data;
    },
  });
}
