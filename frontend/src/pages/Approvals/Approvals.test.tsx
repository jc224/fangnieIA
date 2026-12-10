import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api/client";
import { Approvals } from "./Approvals";

const item = vi.hoisted(() => ({
  id: "a1",
  agent: "sales",
  action_type: "send_follow_up",
  target_label: "Aïssatou Bah",
  text: "Brouillon",
  status: "pending",
  media_url: null,
  quote_url: null,
  editable: true,
  context: null as string | null,
  warnings: [] as string[],
}));

vi.mock("../../api/client", () => ({
  api: {
    GET: vi.fn(async (_path, options) => ({
      data: options.params.query.view === "pending" ? [item] : [],
    })),
    POST: vi.fn(async () => ({ data: item })),
    PATCH: vi.fn(async () => ({ data: item })),
  },
}));

function renderPage() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <Approvals />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const draft = () => screen.findByLabelText("Texte à envoyer à Aïssatou Bah");

describe("Approvals", () => {
  beforeEach(() => vi.clearAllMocks());

  it("valide le texte tel qu'il est affiché, même sans Modifier", async () => {
    renderPage();
    fireEvent.change(await draft(), { target: { value: "Corrigé" } });
    fireEvent.click(screen.getByRole("button", { name: "Valider" }));

    expect(await screen.findByText("Demande validée.")).toBeTruthy();
    expect(api.POST).toHaveBeenCalledWith(
      "/api/v1/approvals/{approval_id}/approve",
      { params: { path: { approval_id: "a1" } }, body: { text: "Corrigé" } },
    );
  });

  it("enregistre une modification sans valider", async () => {
    renderPage();
    fireEvent.change(await draft(), { target: { value: "Corrigé" } });
    fireEvent.click(screen.getByRole("button", { name: "Modifier" }));

    await screen.findByText(/reste à valider/);
    expect(api.PATCH).toHaveBeenCalledOnce();
    expect(api.POST).not.toHaveBeenCalled();
  });

  it("refuse une demande", async () => {
    renderPage();
    await draft();
    fireEvent.click(screen.getByRole("button", { name: "Refuser" }));

    expect(await screen.findByText(/rien n'a été envoyé/)).toBeTruthy();
    expect(api.POST).toHaveBeenCalledWith(
      "/api/v1/approvals/{approval_id}/reject",
      { params: { path: { approval_id: "a1" } } },
    );
  });

  it("montre le message reçu et n'autorise pas à modifier un masquage", async () => {
    item.action_type = "hide_comment";
    item.context = "Fatou : Insulte";
    renderPage();

    expect((await draft()).hasAttribute("readonly")).toBe(true);
    expect(screen.getByText("Fatou : Insulte", { exact: false })).toBeTruthy();
  });
});
