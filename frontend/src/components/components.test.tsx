import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Badge } from "./Badge";
import { DataTable } from "./DataTable";
import { EmptyState } from "./EmptyState";
import { Kpi } from "./Kpi";
import { Panel } from "./Panel";
import { Pill } from "./Pill";
import { Toast } from "./Toast";

afterEach(() => {
  vi.useRealTimers();
});

describe("composants partagés", () => {
  it("affiche un panneau, un indicateur, une pastille et un état vide", () => {
    render(
      <Panel title="Titre">
        <Kpi label="Ventes" value="12" trend="+2" />
        <Pill tone="red">urgent</Pill>
        <EmptyState message="Rien" />
      </Panel>,
    );
    expect(screen.getByRole("heading", { name: "Titre" })).toBeTruthy();
    expect(screen.getByText("+2")).toBeTruthy();
    expect(screen.getByText("urgent").className).toBe("pill red");
    expect(screen.getByText("Rien").className).toBe("empty");
  });

  it("masque le badge quand le compte est nul", () => {
    const { container, rerender } = render(<Badge count={0} />);
    expect(container.textContent).toBe("");
    rerender(<Badge count={3} />);
    expect(screen.getByText("3")).toBeTruthy();
  });

  it("ferme le toast après un délai", () => {
    vi.useFakeTimers();
    const onClose = vi.fn();
    render(<Toast message="Enregistré" onClose={onClose} />);
    act(() => {
      vi.advanceTimersByTime(3200);
    });
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("étiquette les cellules et signale la ligne choisie", () => {
    const onSelect = vi.fn();
    render(
      <DataTable
        columns={[
          { label: "Nom", render: (row: { name: string }) => row.name },
        ]}
        rows={[{ name: "Awa" }]}
        rowKey={(row) => row.name}
        selectedKey="Awa"
        onSelect={onSelect}
      />,
    );
    const cell = screen.getByRole("cell", { name: "Awa" });
    expect(cell.dataset.l).toBe("Nom");
    expect(cell.closest("tr")?.className).toBe("sel");
    fireEvent.click(cell);
    expect(onSelect).toHaveBeenCalledWith({ name: "Awa" });
  });
});
