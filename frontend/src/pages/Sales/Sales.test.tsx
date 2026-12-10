import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Sales } from "./Sales";

vi.mock("../../api/client", () => ({
  api: {
    GET: vi.fn(async () => ({
      data: [
        {
          id: "l1",
          name: "Mariama",
          source: "facebook",
          stage: "new",
          message: "C'est combien ?",
          last_activity_at: "2026-12-10T10:00:00Z",
        },
      ],
    })),
  },
}));

describe("Sales", () => {
  it("affiche le prospect venu d'un commentaire", async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <Sales />
      </QueryClientProvider>,
    );

    expect(await screen.findByText("Mariama")).toBeTruthy();
    expect(screen.getByText("Nouveau")).toBeTruthy();
    expect(screen.getByText("Commentaire Facebook")).toBeTruthy();
    expect(screen.getByText("C'est combien ?")).toBeTruthy();
    expect(screen.getByText("10/12")).toBeTruthy();
  });
});
