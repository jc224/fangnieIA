import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Chat } from "../Home/Chat";
import { Tracking } from "./Tracking";

const server = vi.hoisted(() => ({
  GET: vi.fn(),
  POST: vi.fn(),
}));

vi.mock("../../api/client", () => ({ api: server }));

const lead = {
  id: "l1",
  name: "Mariama",
  source: "facebook",
  stage: "qualified",
  score: 80,
  budget_gnf: null,
};
const kpis = {
  conversations: 4,
  prospects: 2,
  conversion_percent: null,
  revenue_gnf: 0,
  intents: [],
};

server.GET.mockImplementation(async (path: string) => {
  if (path === "/api/v1/leads") return { data: [lead] };
  if (path === "/api/v1/dashboard/kpis") return { data: kpis };
  return { data: [] };
});
server.POST.mockImplementation(async (path: string) =>
  path === "/api/v1/chat"
    ? { data: { agent: "sales", urgent: false, text: "Voici." } }
    : { response: { ok: true } },
);

function show(element: React.ReactNode) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      {element}
    </QueryClientProvider>,
  );
}

describe("Suivi", () => {
  it("n'invente aucun chiffre et avance un prospect d'une étape", async () => {
    show(<Tracking />);
    expect(await screen.findByText("4")).toBeTruthy();
    expect(screen.getAllByText("Bientôt disponible")).toHaveLength(2);

    const column = await screen.findByRole("region", { name: "Qualifié" });
    fireEvent.click(
      within(column).getByRole("button", { name: "Étape suivante" }),
    );
    await vi.waitFor(() =>
      expect(server.POST).toHaveBeenCalledWith("/api/v1/leads/{lead_id}/move", {
        params: { path: { lead_id: "l1" } },
        body: { action: "next" },
      }),
    );
  });

  it("affiche la réponse du chat et son agent", async () => {
    const onAgent = vi.fn();
    show(<Chat onAgent={onAgent} />);
    fireEvent.change(screen.getByLabelText("Votre demande"), {
      target: { value: "Mes prospects ?" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Envoyer" }));
    expect(await screen.findByText("Voici.")).toBeTruthy();
    expect(screen.getByText("Vente")).toBeTruthy();
    expect(onAgent).toHaveBeenCalledWith("sales");
  });
});
