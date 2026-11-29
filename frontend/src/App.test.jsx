import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useOutletContext } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

vi.mock("./hooks/useSituacaoLocais", () => ({ default: () => ({}) }));
vi.mock("./components/Sidebar", () => ({
  default: ({ children, onOpenAbout }) => (
    <aside>
      <button onClick={onOpenAbout}>Sobre</button>
      {children}
    </aside>
  ),
}));
vi.mock("./components/MapView", () => ({
  default: ({
    mapRef,
    mapViewRef,
    onSearchChange,
    onSearch,
    onOpenStation,
  }) => {
    mapRef.current = {
      getCenter: () => ({ lat: -23.5, lng: -46.6 }),
      getZoom: () => 14,
      flyTo: vi.fn(),
    };
    mapViewRef.current = { offsetHeight: 500 };
    return (
      <div>
        <button onClick={() => onSearchChange("Casa")}>Atualizar busca</button>
        <button onClick={(event) => onSearch(event)}>Buscar no mapa</button>
        <button onClick={() => onOpenStation(123)}>Abrir estação</button>
      </div>
    );
  },
}));
vi.mock("./components/MobileNavigation", () => ({
  default: ({ onCloseSheet }) => (
    <button onClick={onCloseSheet}>Fechar painel</button>
  ),
}));
vi.mock("./components/AppDialogs", () => ({
  SavePlaceDialog: ({ open, onSubmit, onNameChange }) =>
    open ? (
      <form aria-label="salvar">
        <button type="button" onClick={() => onNameChange("Casa")}>
          Definir nome
        </button>
        <button type="button" onClick={() => onNameChange(" ")}>
          Definir nome vazio
        </button>
        <button onClick={onSubmit}>Salvar local</button>
      </form>
    ) : null,
  ConfirmDialog: ({ open, onConfirm, onClose }) =>
    open ? (
      <div>
        <button onClick={onConfirm}>Confirmar remoção</button>
        <button onClick={onClose}>Cancelar remoção</button>
      </div>
    ) : null,
  AboutDialog: ({ open, onClose }) =>
    open ? <button onClick={onClose}>Fechar sobre</button> : null,
}));

function DashboardProbe() {
  const context = useOutletContext();
  return (
    <div>
      <button onClick={context.onSavePlace}>Pedir para salvar</button>
      <button onClick={() => context.onRequestRemovePlace(0)}>
        Pedir remoção
      </button>
      <button onClick={context.onCloseInfoSheet}>Fechar informações</button>
      <button onClick={() => context.onOpenStation(7)}>Ir para estação</button>
      <span>{context.selectedStation?.nome || "sem seleção"}</span>
    </div>
  );
}

function renderApp(initialEntry = "/") {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <Routes>
        <Route path="/" element={<App />}>
          <Route index element={<DashboardProbe />} />
          <Route path="informacoes" element={<DashboardProbe />} />
          <Route path="locais" element={<DashboardProbe />} />
          <Route path="estacoes/:codigo" element={<DashboardProbe />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

describe("App shell", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.stubGlobal("matchMedia", () => ({ matches: false }));
    vi.spyOn(window, "scrollTo").mockImplementation(() => {});
  });

  it("restaura locais salvos válidos e persiste alterações no armazenamento", async () => {
    localStorage.setItem(
      "aquaWatchSavedPlaces",
      JSON.stringify([{ name: "Praia", center: [-23.5, -46.6], zoom: 12 }]),
    );
    renderApp();
    fireEvent.click(screen.getByText("Pedir para salvar"));
    fireEvent.click(screen.getByText("Definir nome"));
    fireEvent.click(screen.getByText("Salvar local"));
    await waitFor(() => {
      const places = JSON.parse(localStorage.getItem("aquaWatchSavedPlaces"));
      expect(places).toHaveLength(2);
      expect(places[1]).toMatchObject({
        name: "Casa",
        center: [-23.5, -46.6],
        zoom: 14,
      });
    });
  });

  it("recupera armazenamento inválido usando os locais padrão", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    localStorage.setItem("aquaWatchSavedPlaces", "{");
    renderApp();
    expect(screen.getByText("sem seleção")).toBeInTheDocument();
    await waitFor(() =>
      expect(
        JSON.parse(localStorage.getItem("aquaWatchSavedPlaces")),
      ).toHaveLength(4),
    );
  });

  it("navega para estação e fecha a aba com substituição da rota", () => {
    renderApp("/informacoes");
    fireEvent.click(screen.getByText("Fechar informações"));
    expect(screen.getByText("sem seleção")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Ir para estação"));
    expect(screen.getByText("Ir para estação")).toBeInTheDocument();
    expect(screen.getByText("Abrir estação")).toBeInTheDocument();
  });

  it("aciona os diálogos informativos pelo outlet e salva sem fechar por nome em branco", () => {
    renderApp();
    fireEvent.click(screen.getByText("Sobre"));
    fireEvent.click(screen.getByText("Fechar sobre"));
    fireEvent.click(screen.getByText("Pedir para salvar"));
    fireEvent.click(screen.getByText("Definir nome vazio"));
    fireEvent.click(screen.getByText("Salvar local"));
    expect(screen.getByRole("form", { name: "salvar" })).toBeInTheDocument();
  });
});
