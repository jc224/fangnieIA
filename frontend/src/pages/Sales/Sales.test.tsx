import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Sales } from "./Sales";

vi.mock("../../api/client", () => {
  const lead = {
    id: "l1",
    name: "Mariama",
    source: "facebook",
    stage: "qualified",
    message: "C'est combien ?",
    last_activity_at: "2026-12-10T10:00:00Z",
    need: "Site pour une boutique",
    budget_gnf: 2000000,
    timeline: "now",
    decision_maker: true,
    score: 80,
    temperature: "hot",
    factors: [{ key: "budget", points: 1.1 }],
    follow_ups: [
      { step: "d1", due_at: "2026-12-11T10:00:00Z", status: "planned" },
    ],
  };
  const newcomer = {
    ...lead,
    id: "l2",
    name: "Fanta",
    source: "whatsapp",
    stage: "new",
    need: null,
    budget_gnf: null,
    timeline: null,
    decision_maker: null,
    score: 16,
    temperature: "cold",
    follow_ups: [],
  };
  return { api: { GET: vi.fn(async () => ({ data: [lead, newcomer] })) } };
});

describe("Sales", () => {
  it("affiche la fiche du prospect choisi", async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <Sales />
      </QueryClientProvider>,
    );

    expect(await screen.findByText("Site pour une boutique")).toBeTruthy();
    expect(screen.getByText("Chaud")).toBeTruthy();
    expect(screen.getByText("Moins d'un mois")).toBeTruthy();
    expect(screen.getByText(/2\s000\s000 GNF/)).toBeTruthy();
    expect(screen.getByText(/J\+1 · 11\/12/)).toBeTruthy();

    fireEvent.keyDown(screen.getByText("Fanta").closest("tr")!, {
      key: "Enter",
    });

    expect(screen.getByText("Froid")).toBeTruthy();
    expect(screen.getByText("Aucune relance prévue.")).toBeTruthy();
    expect(screen.getAllByText("Inconnu")).toHaveLength(4);
  });
});
