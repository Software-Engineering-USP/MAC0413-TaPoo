import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import SavedPlacesCard from "./SavedPlacesCard";

const places = [
  { name: "Casa", center: [-23.5, -46.6], zoom: 15 },
  { name: "Trabalho", center: [-23.6, -46.7], zoom: 14 },
];

describe("SavedPlacesCard", () => {
  it("mostra a situação, seleciona e remove locais", () => {
    const onSelect = vi.fn();
    const onRemove = vi.fn();
    render(
      <SavedPlacesCard
        places={places}
        situacoes={{
          "-23.5,-46.6": {
            estado: "ok",
            severidade: "ALERTA",
            rotulo: "Alerta",
            estacoes: 2,
          },
        }}
        onSelect={onSelect}
        onRemove={onRemove}
        onSave={vi.fn()}
      />,
    );

    expect(screen.getByText("Casa")).toBeInTheDocument();
    expect(screen.getByText(/Alerta · 2 esta/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("Casa").closest("button"));
    fireEvent.click(
      screen.getByRole("button", {
        name: "Remover Trabalho dos locais salvos",
      }),
    );
    expect(onSelect).toHaveBeenCalledWith(places[0]);
    expect(onRemove).toHaveBeenCalledWith(1);
  });

  it("mostra estado consultando e aciona salvar pelos botões", () => {
    const onSave = vi.fn();
    render(
      <SavedPlacesCard
        places={places.slice(0, 1)}
        onSave={onSave}
        onSelect={vi.fn()}
        onRemove={vi.fn()}
      />,
    );
    expect(screen.getByText(/Consultando esta/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "+ Salvar Local" }));
    expect(onSave).toHaveBeenCalledOnce();
  });

  it("usa títulos e identificadores da versão em painel", () => {
    render(
      <SavedPlacesCard
        places={places.slice(0, 1)}
        variant="panel"
        onSave={vi.fn()}
        onSelect={vi.fn()}
        onRemove={vi.fn()}
      />,
    );
    expect(
      screen.getByRole("region", { name: "Meus Locais Salvos" }),
    ).toHaveClass("saved-places-panel");
    expect(screen.getByText("Salve um local")).toBeInTheDocument();
  });

  it("rola a lista automaticamente ao adicionar um local no desktop e no mobile", () => {
    const scrollTo = vi.fn();
    HTMLElement.prototype.scrollTo = scrollTo;
    vi.stubGlobal("matchMedia", () => ({ matches: false }));

    const { rerender } = render(
      <SavedPlacesCard
        places={places.slice(0, 1)}
        onSave={vi.fn()}
        onSelect={vi.fn()}
        onRemove={vi.fn()}
      />,
    );
    rerender(
      <SavedPlacesCard
        places={places}
        onSave={vi.fn()}
        onSelect={vi.fn()}
        onRemove={vi.fn()}
      />,
    );
    expect(scrollTo).toHaveBeenLastCalledWith({
      top: expect.any(Number),
      behavior: "smooth",
    });

    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    rerender(
      <SavedPlacesCard
        places={[
          ...places,
          { name: "Parque", center: [-23.7, -46.8], zoom: 13 },
        ]}
        onSave={vi.fn()}
        onSelect={vi.fn()}
        onRemove={vi.fn()}
      />,
    );
    expect(scrollTo).toHaveBeenLastCalledWith({
      left: expect.any(Number),
      behavior: "smooth",
    });
  });

  it("pede as estações próximas de um local salvo", () => {
    const onShowNearby = vi.fn();
    render(
      <SavedPlacesCard
        places={places}
        onSelect={vi.fn()}
        onRemove={vi.fn()}
        onSave={vi.fn()}
        onShowNearby={onShowNearby}
      />,
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Estações próximas de Trabalho" }),
    );
    expect(onShowNearby).toHaveBeenCalledWith(places[1]);
  });

  it("sem a ação, não mostra o botão de estações próximas", () => {
    render(
      <SavedPlacesCard
        places={places}
        onSelect={vi.fn()}
        onRemove={vi.fn()}
        onSave={vi.fn()}
      />,
    );
    expect(
      screen.queryByRole("button", { name: /Estações próximas de/ }),
    ).toBeNull();
  });
});
