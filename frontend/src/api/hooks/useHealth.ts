import { useQuery } from "@tanstack/react-query";
import { api } from "../client";

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/health");
      if (error || !data) throw new Error("health request failed");
      return data;
    },
  });
}
