import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api/client";
import { Social } from "./Social";

const server = vi.hoisted(() => ({
  role: "owner",
  posts: [] as object[],
  interactions: [] as object[],
  statistics: { posts: [] as object[], top: [] as string[], flop: [] },
}));

vi.mock("../../api/client", () => ({
  setCsrfToken: vi.fn(),
  api: {
    GET: vi.fn(async (path: string) => {
      if (path === "/api/v1/me") {
        return { data: { role: server.role }, response: { status: 200 } };
      }
      if (path === "/api/v1/social/posts") {
        return { data: server.posts };
      }
      if (path === "/api/v1/social/statistics") {
        return { data: server.statistics };
      }
      if (path === "/api/v1/social/interactions") {
        return { data: server.interactions };
      }
      const page = {
        id: "1",
        platform: "facebook",
        name: "Fangnie",
        status: "connected",
      };
      return { data: [page] };
    }),
    POST: vi.fn(async () => ({
      data: { authorization_url: "https://social.example/authorize" },
    })),
  },
}));

function renderPage(url = "/reseaux") {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[url]}>
        <Social />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Social", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    server.role = "owner";
    server.posts = [];
    server.interactions = [];
    server.statistics = { posts: [], top: [], flop: [] };
  });

  it("affiche les brouillons avec la version soussou à relire", async () => {
    server.posts = [
      {
        id: "p1",
        platform: "tiktok",
        status: "draft",
        theme: "Astuce",
        format: "video",
        text: "Répondez vite à vos clients",
        text_soussou: "Texte soussou",
        hashtags: ["#Guinée"],
        call_to_action: "Écrivez-nous",
        media_idea: "Plan 1",
        scheduled_at: "2026-12-14T18:00:00Z",
        message: null,
        media_url: null,
        warnings: ["sans engagement"],
      },
    ];
    renderPage();

    expect(await screen.findByText("Répondez vite à vos clients")).toBeTruthy();
    expect(screen.getByText("Brouillon")).toBeTruthy();
    expect(screen.getByText("Version soussou (à relire)")).toBeTruthy();
    expect(screen.getByText(/18:00/)).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain("sans engagement");
  });

  it("envoie une publication Facebook en validation", async () => {
    server.posts = [
      {
        id: "p2",
        platform: "facebook",
        status: "draft",
        hashtags: [],
        warnings: [],
        message: null,
        media_url: null,
        scheduled_at: "2026-12-14T18:00:00Z",
      },
    ];
    renderPage();
    fireEvent.click(
      await screen.findByRole("button", { name: "Envoyer en validation" }),
    );

    await vi.waitFor(() =>
      expect(api.POST).toHaveBeenCalledWith(
        "/api/v1/social/posts/{post_id}/submit",
        {
          params: { path: { post_id: "p2" } },
          body: { account_id: undefined },
        },
      ),
    );
  });

  it("signale une réclamation à reprendre, avec la réponse proposée", async () => {
    server.interactions = [
      {
        id: "i1",
        kind: "comment",
        author_name: "Fatou",
        text: "Mon argent a disparu",
        status: "escalated",
        intent: "reclamation",
        urgency: "critical",
        escalation_reason: "complaint",
        reply_draft: "Nous reprenons votre dossier.",
        warnings: [],
      },
    ];
    renderPage();

    const pill = await screen.findByText("Réclamation · urgent");
    expect(pill.className).toBe("pill red");
    expect(screen.getByText("Transféré")).toBeTruthy();
    expect(screen.getByText(/Nous reprenons votre dossier/)).toBeTruthy();
  });

  it("affiche les statistiques sans inventer les valeurs absentes", async () => {
    const post = {
      post_id: "p3",
      text: "Offre de la semaine",
      reach: 1250,
      views: null,
      interactions: 12,
      clicks: null,
      prospects: 2,
    };
    server.statistics = { posts: [post], top: ["p3"], flop: [] };
    renderPage();

    expect(await screen.findByText("Top 3 de la semaine")).toBeTruthy();
    expect(screen.queryByText("Flop 3 de la semaine")).toBeNull();
    expect(screen.getAllByText("Offre de la semaine")).toHaveLength(2);
    expect(screen.getAllByText("-")).toHaveLength(2);
  });

  it("demande la génération de la semaine", async () => {
    renderPage();
    fireEvent.click(screen.getByRole("button", { name: "Générer la semaine" }));

    await vi.waitFor(() =>
      expect(api.POST).toHaveBeenCalledWith("/api/v1/social/calendar"),
    );
  });

  it("affiche le statut des comptes et le résultat de la connexion", async () => {
    renderPage("/reseaux?connexion=ok");

    expect(await screen.findByText("Fangnie")).toBeTruthy();
    expect(screen.getByText("connecté")).toBeTruthy();
    expect(screen.getByText("non connecté")).toBeTruthy();
    expect(screen.getByText("Compte connecté.")).toBeTruthy();
  });

  it("envoie le propriétaire vers le réseau social", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { assign });
    renderPage();
    fireEvent.click(
      await screen.findByRole("button", { name: "Connecter TikTok" }),
    );

    await vi.waitFor(() =>
      expect(assign).toHaveBeenCalledWith("https://social.example/authorize"),
    );
    expect(api.POST).toHaveBeenCalledWith("/api/v1/social/{platform}/connect", {
      params: { path: { platform: "tiktok" } },
    });
    vi.unstubAllGlobals();
  });

  it("ne propose pas la connexion à un membre", async () => {
    server.role = "member";
    renderPage();

    await screen.findByText("Fangnie");
    expect(screen.queryByRole("button", { name: /TikTok/ })).toBeNull();
  });
});
