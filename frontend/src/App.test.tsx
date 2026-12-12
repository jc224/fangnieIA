import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const server = vi.hoisted(() => ({
  role: "owner" as string | null,
  superadmin: false,
}));

vi.mock("./api/client", () => ({
  setCsrfToken: vi.fn(),
  api: {
    GET: vi.fn(async (path: string) => {
      if (path === "/api/v1/health") return { data: { status: "ok" } };
      if (path === "/api/v1/approvals") return { data: [{ id: "1" }] };
      if (path === "/api/v1/admin/costs") return { data: [] };
      if (path === "/api/v1/dashboard/activity") return { data: [] };
      if (path === "/api/v1/dashboard/kpis") return {};
      return server.role
        ? {
            data: {
              role: server.role,
              is_superadmin: server.superadmin,
              csrf_token: "csrf",
            },
            response: { status: 200 },
          }
        : { response: { status: 401 } };
    }),
    POST: vi.fn(async (path: string) => {
      if (path === "/api/v1/auth/logout") server.role = null;
      const data =
        path === "/api/v1/auth/verify"
          ? { role: "owner", csrf_token: "csrf" }
          : undefined;
      return { data, response: { ok: true, status: 200 } };
    }),
  },
}));

async function findNavigation() {
  return screen.findByRole("navigation", { name: "Navigation" });
}

describe("App", () => {
  beforeEach(() => {
    server.role = "owner";
    server.superadmin = false;
    window.history.pushState({}, "", "/");
  });

  it("affiche la navigation et l'état de l'API", async () => {
    render(<App />);
    const nav = await findNavigation();
    expect(within(nav).getAllByRole("link")).toHaveLength(11);
    expect(await screen.findByText("Service disponible")).toBeTruthy();
  });

  it("ouvre un écran non développé", async () => {
    render(<App />);
    fireEvent.click(await screen.findByRole("link", { name: "Rendez-vous" }));
    expect(
      screen.getByRole("heading", { level: 1, name: "Agent Rendez-vous" }),
    ).toBeTruthy();
    expect(screen.getByText("Bientôt disponible")).toBeTruthy();
  });

  it("bascule entre le mode clair et le mode sombre", async () => {
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Mode sombre" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(screen.getByRole("button", { name: "Mode clair" })).toBeTruthy();
  });

  it("connecte avec un numéro puis un code, et déconnecte", async () => {
    server.role = null;
    render(<App />);
    fireEvent.change(await screen.findByLabelText("Numéro de téléphone"), {
      target: { value: "620000001" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Recevoir le code" }));
    fireEvent.change(await screen.findByLabelText("Code reçu"), {
      target: { value: "123456" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    expect(await findNavigation()).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Se déconnecter" }));
    expect(await screen.findByLabelText("Numéro de téléphone")).toBeTruthy();
  });

  it("affiche le nombre de validations en attente", async () => {
    render(<App />);
    expect(
      await screen.findByRole("link", { name: /^Validations\s*1$/ }),
    ).toBeTruthy();
  });

  it("réserve l'écran des coûts au super-admin", async () => {
    window.history.pushState({}, "", "/admin");
    server.superadmin = true;
    render(<App />);
    expect(
      await screen.findByRole("heading", { level: 1, name: "Coûts" }),
    ).toBeTruthy();
  });

  it("revient au lien reçu après la connexion", async () => {
    server.role = null;
    window.history.pushState({}, "", "/validations?demande=1");
    render(<App />);
    fireEvent.change(await screen.findByLabelText("Numéro de téléphone"), {
      target: { value: "620000001" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Recevoir le code" }));
    fireEvent.change(await screen.findByLabelText("Code reçu"), {
      target: { value: "123456" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    await findNavigation();
    expect(window.location.search).toBe("?demande=1");
  });

  it("masque à un membre les écrans réservés au propriétaire", async () => {
    server.role = "member";
    window.history.pushState({}, "", "/abonnement");
    render(<App />);
    const nav = await findNavigation();
    expect(within(nav).getAllByRole("link")).toHaveLength(8);
    for (const name of ["Suivi", "Modèles IA", "Abonnement"]) {
      expect(within(nav).queryByRole("link", { name })).toBeNull();
    }
    expect(window.location.pathname).toBe("/");
  });
});
