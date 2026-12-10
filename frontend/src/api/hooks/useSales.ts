import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../client";
import type { components } from "../schema";
import { failure } from "./useContent";

export type Product = components["schemas"]["ProductOut"];
export type ProductValues = components["schemas"]["ProductIn"];
export type QuoteSettings = components["schemas"]["QuoteSettings"];
export type QuoteRequest = components["schemas"]["QuoteRequest"];

const PRODUCTS = ["catalog", "products"];
const SETTINGS = ["catalog", "settings"];

export function useProducts() {
  return useQuery({
    queryKey: PRODUCTS,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/catalog/products");
      if (!data) throw failure(error);
      return data;
    },
  });
}

export function useSaveProduct() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: ProductValues }) => {
      const { data, error } = id
        ? await api.PUT("/api/v1/catalog/products/{product_id}", {
            params: { path: { product_id: id } },
            body,
          })
        : await api.POST("/api/v1/catalog/products", { body });
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: PRODUCTS }),
  });
}

export function useImportProducts() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (file: File) => {
      const { data, error } = await api.POST("/api/v1/catalog/import", {
        // The file is sent as it is, not as JSON.
        body: file as unknown as string,
        bodySerializer: (body) => body,
        headers: { "Content-Type": "application/octet-stream" },
      });
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: PRODUCTS }),
  });
}

export function useQuoteSettings() {
  return useQuery({
    queryKey: SETTINGS,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/catalog/quote-settings");
      if (!data) throw failure(error);
      return data;
    },
  });
}

export function useSaveQuoteSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: QuoteSettings) => {
      const { data, error } = await api.PUT("/api/v1/catalog/quote-settings", {
        body,
      });
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: (settings) => queryClient.setQueryData(SETTINGS, settings),
  });
}

export function useQuotes() {
  return useQuery({
    queryKey: ["quotes"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/quotes");
      if (!data) throw failure(error);
      return data;
    },
  });
}

export function useCreateQuote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: QuoteRequest) => {
      const { data, error } = await api.POST("/api/v1/quotes", { body });
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["quotes"] }),
        queryClient.invalidateQueries({ queryKey: ["approvals"] }),
      ]),
  });
}
