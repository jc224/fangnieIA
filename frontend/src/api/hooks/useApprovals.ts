import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../client";
import type { components } from "../schema";

export type Approval = components["schemas"]["Approval"];

export type Decision =
  | { id: string; action: "approve"; text?: string }
  | { id: string; action: "edit"; text: string }
  | { id: string; action: "reject" };

const REFRESH_MS = 30_000;

export function useApprovals(view: "pending" | "history") {
  return useQuery({
    queryKey: ["approvals", view],
    refetchInterval: REFRESH_MS,
    queryFn: async () => {
      const { data } = await api.GET("/api/v1/approvals", {
        params: { query: { view } },
      });
      if (!data) throw new Error("approvals request failed");
      return data;
    },
  });
}

/** Check the signed link received by WhatsApp. */
export function useLinkedApproval(id: string | null, signature: string | null) {
  return useQuery({
    queryKey: ["approvals", "link", id, signature],
    enabled: id !== null,
    retry: false,
    queryFn: async () => {
      const { data } = await api.GET("/api/v1/approvals/{approval_id}", {
        params: {
          path: { approval_id: id! },
          query: { signature },
        },
      });
      if (!data) throw new Error("invalid approval link");
      return data;
    },
  });
}

function send(decision: Decision) {
  const params = { path: { approval_id: decision.id } };
  if (decision.action === "approve") {
    return api.POST("/api/v1/approvals/{approval_id}/approve", {
      params,
      body: { text: decision.text },
    });
  }
  if (decision.action === "edit") {
    return api.PATCH("/api/v1/approvals/{approval_id}", {
      params,
      body: { text: decision.text },
    });
  }
  return api.POST("/api/v1/approvals/{approval_id}/reject", { params });
}

export function useDecideApproval() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (decision: Decision) => {
      const { data } = await send(decision);
      if (!data) throw new Error("decision failed");
      return data;
    },
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["approvals"] }),
        queryClient.invalidateQueries({ queryKey: ["social", "posts"] }),
      ]),
  });
}
