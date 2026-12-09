import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App";

vi.mock("./api/client", () => ({
  api: { GET: vi.fn().mockResolvedValue({ data: { status: "ok" } }) },
}));

describe("App", () => {
  it("affiche la navigation et l'état de l'API", async () => {
    render(<App />);
    const nav = screen.getByRole("navigation", { name: "Navigation" });
    expect(within(nav).getAllByRole("link")).toHaveLength(11);
    expect(await screen.findByText("Service disponible")).toBeTruthy();
  });

  it("ouvre un écran non développé", () => {
    render(<App />);
    fireEvent.click(screen.getByRole("link", { name: "Vente" }));
    expect(
      screen.getByRole("heading", { level: 1, name: "Agent Vente" }),
    ).toBeTruthy();
    expect(screen.getByText("Bientôt disponible")).toBeTruthy();
  });

  it("bascule entre le mode clair et le mode sombre", () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Mode sombre" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(screen.getByRole("button", { name: "Mode clair" })).toBeTruthy();
  });
});
