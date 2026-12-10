import { useQuery } from "@tanstack/react-query";
import { api } from "../client";
import type { components } from "../schema";

export type PostStatistics = components["schemas"]["PostStatisticsOut"];

export function useStatistics() {
  return useQuery({
    queryKey: ["social", "statistics"],
    queryFn: async () => {
      const { data } = await api.GET("/api/v1/social/statistics");
      if (!data) throw new Error("statistics request failed");
      return data;
    },
  });
}
