import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import fr from "../../i18n/fr.json";
import { api } from "../client";
import type { components } from "../schema";

export type SocialPost = components["schemas"]["SocialPostOut"];
export type BusinessProfile = components["schemas"]["BusinessProfile"];
export type DraftRequest = components["schemas"]["DraftRequest"];
export type Interaction = components["schemas"]["SocialInteractionOut"];

/** The API explains a refusal in `detail`; validation errors are a list. */
export function failure(error: { detail?: unknown } | undefined) {
  const detail = error?.detail;
  return new Error(
    typeof detail === "string" ? detail : fr.social.genericError,
  );
}

const POSTS_REFRESH_MS = 60_000;

export function usePosts() {
  return useQuery({
    queryKey: ["social", "posts"],
    // TikTok takes a few minutes to confirm a publication.
    refetchInterval: POSTS_REFRESH_MS,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/social/posts");
      if (!data) throw failure(error);
      return data;
    },
  });
}

export function useGenerateWeek() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/social/calendar");
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["social", "posts"] }),
  });
}

export function useDraftPost() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: DraftRequest) => {
      const { data, error } = await api.POST("/api/v1/social/posts", { body });
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["social", "posts"] }),
  });
}

export function useBusinessProfile() {
  return useQuery({
    queryKey: ["social", "profile"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/social/profile");
      if (!data) throw failure(error);
      return data;
    },
  });
}

export function useSaveProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: BusinessProfile) => {
      const { data, error } = await api.PUT("/api/v1/social/profile", { body });
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: (profile) =>
      queryClient.setQueryData(["social", "profile"], profile),
  });
}

/** A change of a post also changes what waits for validation. */
export function useRefreshSocial() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["social", "posts"] }),
      queryClient.invalidateQueries({ queryKey: ["approvals"] }),
    ]);
}

export function useSubmitPost() {
  const refresh = useRefreshSocial();
  return useMutation({
    mutationFn: async (post: { id: string; accountId?: string }) => {
      const { data, error } = await api.POST(
        "/api/v1/social/posts/{post_id}/submit",
        {
          params: { path: { post_id: post.id } },
          body: { account_id: post.accountId },
        },
      );
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: refresh,
  });
}

export function useAttachPhoto() {
  const refresh = useRefreshSocial();
  return useMutation({
    mutationFn: async ({ id, file }: { id: string; file: File }) => {
      const { data, error } = await api.PUT(
        "/api/v1/social/posts/{post_id}/photo",
        {
          params: { path: { post_id: id } },
          // The file is sent as it is, not as JSON.
          body: file as unknown as string,
          bodySerializer: (body) => body,
          headers: { "Content-Type": "application/octet-stream" },
        },
      );
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: refresh,
  });
}

const INTERACTIONS_REFRESH_MS = 30_000;

export function useInteractions() {
  return useQuery({
    queryKey: ["social", "interactions"],
    refetchInterval: INTERACTIONS_REFRESH_MS,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/social/interactions");
      if (!data) throw failure(error);
      return data;
    },
  });
}
