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

describe("SavedPlacesCard com a conta", () => {
  function estado(overrides = {}) {
    return {
      modo: "conta",
      estado: "pronto",
      erro: "",
      limparErro: vi.fn(),
      importacao: {
        pendentes: 0,
        importando: false,
        importar: vi.fn(),
        dispensar: vi.fn(),
      },
      ...overrides,
    };
  }

  function renderCard(savedPlacesState, props = {}) {
    return render(
      <SavedPlacesCard
        places={places}
        onSelect={vi.fn()}
        onRemove={vi.fn()}
        onSave={vi.fn()}
        savedPlacesState={savedPlacesState}
        {...props}
      />,
    );
  }

  it("edita um local e indica que a lista é da conta", () => {
    const onEdit = vi.fn();
    renderCard(estado(), { onEdit });
    expect(screen.getByText("Na sua conta")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Editar Trabalho" }));
    expect(onEdit).toHaveBeenCalledWith(places[1]);
  });

  it("mostra o carregamento e o erro, que pode ser fechado", () => {
    const limparErro = vi.fn();
    renderCard(
      estado({ estado: "carregando", erro: "Sem conexão", limparErro }),
    );
    expect(
      screen.getByText("Carregando os locais da sua conta…"),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Sem conexão");
    fireEvent.click(screen.getByRole("button", { name: "Fechar aviso" }));
    expect(limparErro).toHaveBeenCalledOnce();
  });

  it.each([
    [1, "Você tem 1 local salvo só neste navegador."],
    [3, "Você tem 3 locais salvos só neste navegador."],
  ])("oferece importar %s local(is)", (pendentes, texto) => {
    const importacao = {
      pendentes,
      importando: false,
      importar: vi.fn().mockResolvedValue(pendentes),
      dispensar: vi.fn(),
    };
    renderCard(estado({ importacao }));
    expect(screen.getByText(new RegExp(texto))).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Importar" }));
    fireEvent.click(screen.getByRole("button", { name: "Agora não" }));
    expect(importacao.importar).toHaveBeenCalledOnce();
    expect(importacao.dispensar).toHaveBeenCalledOnce();
  });

  it("desabilita a oferta enquanto importa", () => {
    renderCard(
      estado({
        importacao: {
          pendentes: 2,
          importando: true,
          importar: vi.fn(),
          dispensar: vi.fn(),
        },
      }),
    );
    expect(screen.getByRole("button", { name: "Importando…" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Agora não" })).toBeDisabled();
    expect(screen.queryByText("Na sua conta")).toBeInTheDocument();
  });

  it("no navegador, sem estado da conta, não mostra avisos", () => {
    renderCard(undefined);
    expect(screen.queryByText("Na sua conta")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
