import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../client";
import type { components } from "../schema";
import { failure } from "./useContent";

export type Invoice = components["schemas"]["InvoiceOut"];
export type Method = components["schemas"]["InvoicePayment"]["method"];

const SUBSCRIPTION = ["subscription"];
// The link is created by the worker and the payment confirmed by Djomy.
const PENDING_REFRESH_MS = 3000;

export function useSubscription() {
  return useQuery({
    queryKey: SUBSCRIPTION,
    refetchInterval: (query) =>
      query.state.data?.invoices.some(
        (invoice) => invoice.creating_link || invoice.payment_url,
      )
        ? PENDING_REFRESH_MS
        : false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/subscription");
      if (!data) throw failure(error);
      return data;
    },
  });
}

export function usePayInvoice() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, method }: { id: string; method: Method }) => {
      const { data, error } = await api.POST(
        "/api/v1/subscription/invoices/{invoice_id}/pay",
        { params: { path: { invoice_id: id } }, body: { method } },
      );
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: (subscription) =>
      queryClient.setQueryData(SUBSCRIPTION, subscription),
  });
}
