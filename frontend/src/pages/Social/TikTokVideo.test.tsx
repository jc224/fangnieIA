import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api/client";
import { TikTokVideo } from "./TikTokVideo";

const post = vi.hoisted(() => ({
  id: "p1",
  platform: "tiktok",
  status: "draft",
  text: "Notre boutique",
  call_to_action: "",
  hashtags: ["#Guinée"],
  media_url: "/api/v1/social/media/m1",
  tiktok_mode: null,
  warnings: [],
}));

vi.mock("../../api/client", () => ({
  setCsrfToken: vi.fn(),
  api: {
    GET: vi.fn(async (path: string) => {
      if (path === "/api/v1/social/posts") return { data: [post] };
      if (path === "/api/v1/social/tiktok/settings") {
        return { data: { audited: false, video_max_mb: 1 } };
      }
      return {
        data: {
          nickname: "Boutique",
          privacy_options: ["MUTUAL_FOLLOW_FRIENDS", "SELF_ONLY"],
          comment_disabled: false,
          duet_disabled: true,
          stitch_disabled: true,
          max_duration_s: 600,
        },
      };
    }),
    POST: vi.fn(async () => ({ data: post })),
  },
}));

function renderPage(url: string) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[url]}>
        <TikTokVideo />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const box = (name: string | RegExp) =>
  screen.getByRole<HTMLInputElement>("checkbox", { name });

describe("TikTokVideo", () => {
  beforeEach(() => vi.clearAllMocks());

  it("refuses a file over the limit without sending it", async () => {
    renderPage("/reseaux/video");
    await screen.findByText(/Taille maximale/);
    const file = new File([new Uint8Array(2 * 1024 * 1024)], "video.mp4");

    fireEvent.change(screen.getByLabelText("Vidéo (MP4 ou MOV)"), {
      target: { files: [file] },
    });

    expect(screen.getByText("Vidéo trop lourde.")).toBeTruthy();
    expect(api.POST).not.toHaveBeenCalled();
  });

  it("preselects nothing and sends the choices of the user", async () => {
    renderPage("/reseaux/video?post=p1");
    const privacy = await screen.findByLabelText<HTMLSelectElement>(
      "Qui peut voir la vidéo",
    );

    expect(privacy.value).toBe("");
    expect(box("Commentaires").checked).toBe(false);
    expect(box("Duo").disabled).toBe(true);
    expect(
      screen.getByRole<HTMLOptionElement>("option", { name: "Amis" }).disabled,
    ).toBe(true);
    expect(screen.getByText(/confirmation d'utilisation/)).toBeTruthy();

    const submit = screen.getByRole<HTMLButtonElement>("button", {
      name: "Envoyer en validation",
    });
    fireEvent.click(box(/fait de la publicité/));
    expect(submit.disabled).toBe(true);
    fireEvent.click(box(/Votre marque/));
    fireEvent.change(privacy, { target: { value: "SELF_ONLY" } });
    fireEvent.click(submit);

    await vi.waitFor(() => expect(api.POST).toHaveBeenCalled());
    expect(vi.mocked(api.POST).mock.calls[0][1]).toMatchObject({
      body: {
        mode: "direct",
        privacy_level: "SELF_ONLY",
        allow_comment: false,
        your_brand: true,
        branded: false,
        consent: true,
        caption: "Notre boutique\n\n#Guinée",
      },
    });
  });
});
