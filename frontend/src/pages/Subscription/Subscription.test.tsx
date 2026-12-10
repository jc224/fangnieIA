import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { Subscription } from "./Subscription";

const server = vi.hoisted(() => {
  const invoice = {
    id: "i1",
    number: "F-2026-12",
    period_start: "2026-12-01",
    amount_gnf: 350000,
    status: "due",
    method: null,
    payment_url: null as string | null,
    creating_link: false,
  };
  const overview = (url: string | null) => ({
    plan: "pro",
    price_gnf: 350000,
    next_invoice_on: "2027-01-01",
    invoices: [{ ...invoice, payment_url: url }],
  });
  return {
    GET: vi.fn(async () => ({ data: overview(null) })),
    POST: vi.fn(async () => ({
      data: overview("https://pay.test/L-1"),
    })),
  };
});

vi.mock("../../api/client", () => ({ api: server }));

describe("Subscription", () => {
  it("paie la facture avec le moyen choisi", async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <Subscription />
      </QueryClientProvider>,
      { wrapper: MemoryRouter },
    );

    fireEvent.click(await screen.findByRole("button", { name: "MTN MoMo" }));
    fireEvent.click(screen.getByRole("button", { name: /^Payer 350/ }));

    const link = await screen.findByRole("link", {
      name: "Ouvrir la page de paiement",
    });
    expect(link.getAttribute("href")).toBe("https://pay.test/L-1");
    expect(server.POST).toHaveBeenCalledWith(
      "/api/v1/subscription/invoices/{invoice_id}/pay",
      {
        params: { path: { invoice_id: "i1" } },
        body: { method: "mtn_momo" },
      },
    );
  });
});
