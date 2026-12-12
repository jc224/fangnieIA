import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { Catalog } from "./Catalog";

vi.mock("../../api/client", () => {
  const product = {
    id: "p1",
    name: "Site vitrine",
    description: "",
    unit: "forfait",
    unit_price_gnf: 3500000,
    price_is_minimum: false,
    active: true,
  };
  const GET = vi.fn(async (path: string) => ({
    data: path.endsWith("products") ? [product] : { role: "owner" },
    response: { status: 200 },
  }));
  return { api: { GET }, setCsrfToken: vi.fn() };
});

// jsdom does not implement modal dialogs.
HTMLDialogElement.prototype.showModal = function () {
  this.open = true;
};
HTMLDialogElement.prototype.close = function () {
  this.open = false;
  this.dispatchEvent(new Event("close"));
};

describe("Catalog", () => {
  it("ouvre le produit choisi dans une fenêtre préremplie", async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <Catalog />
      </QueryClientProvider>,
      { wrapper: MemoryRouter },
    );
    await screen.findByRole("button", { name: "Ajouter un produit" });
    expect(screen.queryByRole("dialog")).toBeNull();

    fireEvent.click(await screen.findByText("Site vitrine"));

    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(screen.getByDisplayValue("Site vitrine")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Fermer" }));

    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
