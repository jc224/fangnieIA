import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "../client";
import type { components } from "../schema";

export type SocialAccount = components["schemas"]["SocialAccountOut"];
export type Platform = SocialAccount["platform"];

export function useSocialAccounts() {
  return useQuery({
    queryKey: ["social", "accounts"],
    queryFn: async () => {
      const { data } = await api.GET("/api/v1/social/accounts");
      if (!data) throw new Error("social accounts request failed");
      return data;
    },
  });
}

/** Send the browser to the social network, which brings it back to /reseaux. */
export function useConnectAccount() {
  return useMutation({
    mutationFn: async (platform: Platform) => {
      const { data } = await api.POST("/api/v1/social/{platform}/connect", {
        params: { path: { platform } },
      });
      if (!data) throw new Error("connection request failed");
      window.location.assign(data.authorization_url);
    },
  });
}
