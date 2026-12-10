import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "../client";
import type { components } from "../schema";
import { failure, useRefreshSocial } from "./useContent";

export type TikTokSubmission = components["schemas"]["TikTokSubmission"];
export type PrivacyLevel = NonNullable<TikTokSubmission["privacy_level"]>;
export type CreatorInfo = components["schemas"]["CreatorInfoOut"];

export function useTikTokSettings() {
  return useQuery({
    queryKey: ["social", "tiktok", "settings"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/social/tiktok/settings");
      if (!data) throw failure(error);
      return data;
    },
  });
}

/** TikTok requires the latest settings each time the screen is shown. */
export function useCreator(enabled: boolean) {
  return useQuery({
    queryKey: ["social", "tiktok", "creator"],
    enabled,
    gcTime: 0,
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/social/tiktok/creator");
      if (!data) throw failure(error);
      return data;
    },
  });
}

export function useImportVideo() {
  const refresh = useRefreshSocial();
  return useMutation({
    mutationFn: async ({ file, postId }: { file: File; postId?: string }) => {
      const { data, error } = await api.POST("/api/v1/social/videos", {
        params: { query: { post_id: postId } },
        // The file is sent as it is; its name stays on the phone.
        body: file as unknown as string,
        bodySerializer: (body) => body,
        headers: { "Content-Type": "application/octet-stream" },
      });
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: refresh,
  });
}

export function useProposeCaption() {
  const refresh = useRefreshSocial();
  return useMutation({
    mutationFn: async (draft: { id: string; description: string }) => {
      const { data, error } = await api.POST(
        "/api/v1/social/posts/{post_id}/caption",
        {
          params: { path: { post_id: draft.id } },
          body: { description: draft.description },
        },
      );
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: refresh,
  });
}

export function useSubmitTikTok() {
  const refresh = useRefreshSocial();
  return useMutation({
    mutationFn: async (post: { id: string; body: TikTokSubmission }) => {
      const { data, error } = await api.POST(
        "/api/v1/social/posts/{post_id}/tiktok",
        { params: { path: { post_id: post.id } }, body: post.body },
      );
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: refresh,
  });
}

export function useConfirmShare() {
  const refresh = useRefreshSocial();
  return useMutation({
    mutationFn: async (id: string) => {
      const { data, error } = await api.POST(
        "/api/v1/social/posts/{post_id}/shared",
        { params: { path: { post_id: id } } },
      );
      if (!data) throw failure(error);
      return data;
    },
    onSuccess: refresh,
  });
}

/** The file of a validated video, loaded ahead so that sharing takes one tap. */
export function useVideoFile(url: string) {
  return useQuery({
    queryKey: ["social", "video-file", url],
    staleTime: Infinity,
    gcTime: 0,
    queryFn: async () => {
      const mediaId = url.slice(url.lastIndexOf("/") + 1);
      const { data, error } = await api.GET("/api/v1/social/media/{media_id}", {
        params: { path: { media_id: mediaId } },
        parseAs: "blob",
      });
      if (!data) throw failure(error);
      const blob = data as unknown as Blob;
      const name = blob.type === "video/mp4" ? "video.mp4" : "video.mov";
      return new File([blob], name, { type: blob.type });
    },
  });
}
