import { useState } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import {
  MemoryRouter,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useOutletContext,
} from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const { session, mapFlight } = vi.hoisted(() => ({
  session: { value: null },
  mapFlight: vi.fn(),
}));

vi.mock("./hooks/useSessao", () => ({ default: () => session.value }));
vi.mock("./hooks/useSituacaoLocais", () => ({ default: () => ({}) }));
vi.mock("./components/Sidebar", () => ({
  default: ({
    children,
    onOpenAbout,
    onOpenAccount,
    accountActionLabel,
    accountActionTitle,
    savedPlaces,
    onSelectPlace,
    onShowNearbyPlace,
  }) => (
    <aside>
      <button onClick={onOpenAbout}>Sobre</button>
      <button onClick={onOpenAccount} title={accountActionTitle}>
        {accountActionLabel}
      </button>
      <button onClick={() => savedPlaces[0] && onSelectPlace(savedPlaces[0])}>
        Selecionar local salvo
      </button>
      <button
        onClick={() =>
          onShowNearbyPlace({ name: "Praia", center: [-23.9, -46.3] })
        }
      >
        Próximas da Praia
      </button>
      {children}
    </aside>
  ),
}));
vi.mock("./components/MapView", () => ({
  default: function MockMapView({
    mapRef,
    mapViewRef,
    searchInputRef,
    searchQuery,
    onSearchChange,
    onSearch,
    onOpenStation,
    nearbyRequest,
    isPickingPlace,
    onPickPlace,
    onCancelPickPlace,
    pickedPlace,
  }) {
    const [mapAvailable, setMapAvailable] = useState(true);
    mapRef.current = mapAvailable
      ? {
          getCenter: () => ({ lat: -23.5, lng: -46.6 }),
          getZoom: () => 14,
          flyTo: mapFlight,
        }
      : null;
    mapViewRef.current = { offsetHeight: 500 };
    return (
      <div>
        <form onSubmit={onSearch}>
          <input
            ref={searchInputRef}
            aria-label="Buscar local salvo"
            value={searchQuery}
            onChange={(event) => onSearchChange(event.target.value)}
          />
          <button type="submit">Buscar local salvo</button>
        </form>
        <button onClick={() => setMapAvailable(false)}>Desativar mapa</button>
        <button onClick={() => onSearchChange("Casa")}>Atualizar busca</button>
        <button onClick={(event) => onSearch(event)}>Buscar no mapa</button>
        <button onClick={() => onOpenStation(123)}>Abrir estação</button>
        {isPickingPlace && (
          <>
            <button onClick={() => onPickPlace({ lat: -23.5, lng: -46.6 }, 14)}>
              Apontar no mapa
            </button>
            <button onClick={onCancelPickPlace}>Cancelar escolha</button>
          </>
        )}
        {pickedPlace && <span>Ponto escolhido: {pickedPlace.join(",")}</span>}
        {nearbyRequest && (
          <span>
            Próximas de {nearbyRequest.label} em{" "}
            {nearbyRequest.center.join(",")}
          </span>
        )}
      </div>
    );
  },
}));
vi.mock("./components/MobileNavigation", () => ({
  default: ({ onCloseSheet, onOpenAccount }) => (
    <>
      <button onClick={onCloseSheet}>Fechar painel</button>
      <button onClick={onOpenAccount}>Abrir conta móvel</button>
    </>
  ),
}));
vi.mock("./components/AppDialogs", () => ({
  SavePlaceDialog: ({
    open,
    mode,
    onSubmit,
    onClose,
    onNameChange,
    onRadiusChange,
  }) =>
    open ? (
      <form aria-label="salvar">
        <span>Modo: {mode}</span>
        <button type="button" onClick={() => onRadiusChange(20)}>
          Raio de 20 km
        </button>
        <button type="button" onClick={onClose}>
          Fechar salvar
        </button>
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
  const navigate = useNavigate();
  const location = useLocation();
  return (
    <div>
      <span>Rota: {location.pathname}</span>
      <button onClick={context.onSavePlace}>Pedir para salvar</button>
      <button onClick={() => context.onRequestRemovePlace(0)}>
        Pedir remoção
      </button>
      <button onClick={() => context.onEditSavedPlace(context.savedPlaces[0])}>
        Pedir edição
      </button>
      <span>
        Locais:{" "}
        {context.savedPlaces
          .map((place) => `${place.name}/${place.raioKm ?? "padrão"}`)
          .join(", ")}
      </span>
      <button onClick={context.onCloseInfoSheet}>Fechar informações</button>
      <button onClick={() => context.onOpenStation(7)}>Ir para estação</button>
      <button onClick={() => navigate("/informacoes")}>
        Abrir informações
      </button>
      <button
        onClick={() =>
          context.savedPlaces[0] &&
          context.onSelectSavedPlace(context.savedPlaces[0])
        }
      >
        Selecionar local do painel
      </button>
      <span>{context.selectedStation?.nome || "sem seleção"}</span>
    </div>
  );
}

function appTree(initialEntry = "/") {
  return (
    <MemoryRouter initialEntries={[initialEntry]}>
      <Routes>
        <Route path="/" element={<App />}>
          <Route index element={<DashboardProbe />} />
          <Route path="informacoes" element={<DashboardProbe />} />
          <Route path="locais" element={<DashboardProbe />} />
          <Route path="estacoes/:codigo" element={<DashboardProbe />} />
        </Route>
      </Routes>
    </MemoryRouter>
  );
}

function renderApp(initialEntry = "/") {
  return render(appTree(initialEntry));
}

describe("App shell", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
    mapFlight.mockClear();
    session.value = {
      conta: null,
      token: null,
      estado: "desconectada",
      mensagem: "",
      autenticar: vi.fn(),
      sair: vi.fn(),
      revalidar: vi.fn(),
    };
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
    fireEvent.click(screen.getByText("Apontar no mapa"));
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
    fireEvent.click(screen.getByText("Apontar no mapa"));
    fireEvent.click(screen.getByText("Definir nome vazio"));
    fireEvent.click(screen.getByText("Salvar local"));
    expect(screen.getByRole("form", { name: "salvar" })).toBeInTheDocument();
  });

  it("exibe os estados da conta e abre o diálogo pelo cabeçalho e pela navegação móvel", () => {
    const view = renderApp();
    expect(screen.getByTitle("Entrar ou criar conta")).toHaveTextContent(
      "Entrar",
    );

    session.value = { ...session.value, estado: "verificando", token: "token" };
    view.rerender(appTree());
    expect(screen.getByTitle("Tentar confirmar sua sessão")).toHaveTextContent(
      "Verificando…",
    );

    session.value = { ...session.value, estado: "indisponivel" };
    view.rerender(appTree());
    expect(screen.getByTitle("Tentar confirmar sua sessão")).toHaveTextContent(
      "Reconectar",
    );
    fireEvent.click(screen.getByTitle("Tentar confirmar sua sessão"));
    expect(
      screen.getByRole("dialog", { name: "Verificar sessão" }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Fechar conta" }));

    session.value = {
      ...session.value,
      conta: { nome: "Ana Maria", email: "ana@example.com" },
      estado: "ativa",
    };
    view.rerender(appTree());
    expect(screen.getByTitle("Conta de Ana Maria")).toHaveTextContent("Ana");
    fireEvent.click(screen.getByText("Abrir conta móvel"));
    expect(
      screen.getByRole("dialog", { name: "Sua conta" }),
    ).toBeInTheDocument();
  });

  it("busca local salvo, trata busca inválida e remove um local", async () => {
    localStorage.setItem(
      "aquaWatchSavedPlaces",
      JSON.stringify([{ name: "Casa", center: [-23.5, -46.6], zoom: 12 }]),
    );
    renderApp();
    const input = screen.getByLabelText("Buscar local salvo");
    const search = screen.getByRole("button", { name: "Buscar local salvo" });

    fireEvent.click(search);
    expect(mapFlight).not.toHaveBeenCalled();

    fireEvent.change(input, { target: { value: "Trabalho" } });
    fireEvent.click(search);
    expect(input.validity.valid).toBe(false);
    expect(input.validationMessage).toBe("Local salvo não encontrado.");

    fireEvent.change(input, { target: { value: "casa" } });
    expect(input.validity.valid).toBe(true);
    fireEvent.click(search);
    expect(mapFlight).toHaveBeenCalledWith([-23.5, -46.6], 12);

    fireEvent.click(screen.getByText("Pedir remoção"));
    fireEvent.click(screen.getByText("Confirmar remoção"));
    await waitFor(() => {
      expect(JSON.parse(localStorage.getItem("aquaWatchSavedPlaces"))).toEqual(
        [],
      );
    });
  });

  it("só abre o diálogo de um local novo depois de apontar no mapa", () => {
    renderApp();
    fireEvent.click(screen.getByText("Pedir para salvar"));
    expect(screen.queryByRole("form", { name: "salvar" })).toBeNull();

    fireEvent.click(screen.getByText("Cancelar escolha"));
    expect(screen.queryByText("Apontar no mapa")).toBeNull();
    expect(screen.queryByRole("form", { name: "salvar" })).toBeNull();

    fireEvent.click(screen.getByText("Pedir para salvar"));
    fireEvent.click(screen.getByText("Apontar no mapa"));
    expect(screen.getByText("Modo: novo")).toBeInTheDocument();
    expect(
      screen.getByText("Ponto escolhido: -23.5,-46.6"),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByText("Fechar salvar"));
    expect(screen.queryByText(/Ponto escolhido/)).toBeNull();
  });

  it("volta ao mapa no celular para apontar o local e seleciona local salvo", () => {
    localStorage.setItem(
      "aquaWatchSavedPlaces",
      JSON.stringify([{ name: "Casa", center: [-23.5, -46.6], zoom: 12 }]),
    );
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    renderApp("/locais");

    expect(screen.getByText("Rota: /locais")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Pedir para salvar"));
    expect(screen.getByText("Apontar no mapa")).toBeInTheDocument();
    expect(screen.getByText("Rota: /")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Desativar mapa"));
    fireEvent.click(screen.getByText("Selecionar local do painel"));
    expect(mapFlight).not.toHaveBeenCalled();
  });

  it("registra erro se o navegador bloquear a persistência dos locais", () => {
    const failure = vi.spyOn(console, "error").mockImplementation(() => {});
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("storage bloqueado");
    });

    renderApp();

    expect(failure).toHaveBeenCalledWith(
      "Unable to save map locations.",
      expect.any(Error),
    );
  });

  it("sincroniza navegação e rolagem no mobile e limpa os listeners", () => {
    const clientHeight = Object.getOwnPropertyDescriptor(
      HTMLElement.prototype,
      "clientHeight",
    );
    const scrollHeight = Object.getOwnPropertyDescriptor(
      HTMLElement.prototype,
      "scrollHeight",
    );
    const scrollTo = HTMLElement.prototype.scrollTo;
    Object.defineProperty(HTMLElement.prototype, "clientHeight", {
      configurable: true,
      get() {
        return this.classList?.contains("app-shell") ? 500 : 0;
      },
    });
    Object.defineProperty(HTMLElement.prototype, "scrollHeight", {
      configurable: true,
      get() {
        return this.classList?.contains("app-shell") ? 1200 : 0;
      },
    });
    HTMLElement.prototype.scrollTo = vi.fn();
    vi.stubGlobal("matchMedia", () => ({ matches: true }));

    try {
      const view = renderApp("/informacoes");
      const shell = document.querySelector(".app-shell");
      expect(HTMLElement.prototype.scrollTo).toHaveBeenCalledWith({
        top: 325,
        behavior: "smooth",
      });

      shell.scrollTop = 0;
      fireEvent.scroll(shell);
      shell.scrollTop = 325;
      fireEvent.scroll(shell);
      fireEvent.click(screen.getByText("Fechar painel"));

      shell.scrollTop = 10;
      fireEvent.scroll(shell);
      expect(screen.getByText("Abrir informações")).toBeInTheDocument();
      shell.scrollTop = 0;
      fireEvent.scroll(shell);
      expect(screen.getByText("sem seleção")).toBeInTheDocument();

      view.unmount();
    } finally {
      if (clientHeight) {
        Object.defineProperty(
          HTMLElement.prototype,
          "clientHeight",
          clientHeight,
        );
      } else {
        delete HTMLElement.prototype.clientHeight;
      }
      if (scrollHeight) {
        Object.defineProperty(
          HTMLElement.prototype,
          "scrollHeight",
          scrollHeight,
        );
      } else {
        delete HTMLElement.prototype.scrollHeight;
      }
      if (scrollTo) HTMLElement.prototype.scrollTo = scrollTo;
      else delete HTMLElement.prototype.scrollTo;
    }
  });

  it("leva o pedido de estações próximas de um local salvo até o mapa", () => {
    renderApp("/locais");
    fireEvent.click(screen.getByText("Próximas da Praia"));
    expect(
      screen.getByText("Próximas de Praia em -23.9,-46.3"),
    ).toBeInTheDocument();
  });

  describe("raio e edição dos locais salvos", () => {
    const praia = { name: "Praia", center: [-23.5, -46.6], zoom: 12 };

    it("salva um local novo com o raio escolhido", async () => {
      localStorage.setItem("aquaWatchSavedPlaces", JSON.stringify([praia]));
      renderApp();
      fireEvent.click(screen.getByText("Pedir para salvar"));
      fireEvent.click(screen.getByText("Apontar no mapa"));
      expect(screen.getByText("Modo: novo")).toBeInTheDocument();
      fireEvent.click(screen.getByText("Definir nome"));
      fireEvent.click(screen.getByText("Raio de 20 km"));
      fireEvent.click(screen.getByText("Salvar local"));

      expect(
        await screen.findByText("Locais: Praia/padrão, Casa/20"),
      ).toBeInTheDocument();
      expect(screen.queryByRole("form", { name: "salvar" })).toBeNull();
    });

    it("edita o nome e o raio de um local", async () => {
      localStorage.setItem("aquaWatchSavedPlaces", JSON.stringify([praia]));
      renderApp();
      fireEvent.click(screen.getByText("Pedir edição"));
      expect(screen.getByText("Modo: editar")).toBeInTheDocument();
      fireEvent.click(screen.getByText("Definir nome"));
      fireEvent.click(screen.getByText("Raio de 20 km"));
      fireEvent.click(screen.getByText("Salvar local"));

      expect(await screen.findByText("Locais: Casa/20")).toBeInTheDocument();
      const [salvo] = JSON.parse(localStorage.getItem("aquaWatchSavedPlaces"));
      expect(salvo).toMatchObject({ name: "Casa", raioKm: 20, zoom: 12 });
    });

    it("editar um local no meio da escolha encerra a escolha", () => {
      localStorage.setItem("aquaWatchSavedPlaces", JSON.stringify([praia]));
      renderApp();
      fireEvent.click(screen.getByText("Pedir para salvar"));
      expect(screen.getByText("Apontar no mapa")).toBeInTheDocument();

      fireEvent.click(screen.getByText("Pedir edição"));

      expect(screen.queryByText("Apontar no mapa")).toBeNull();
      expect(screen.queryByText(/Ponto escolhido/)).toBeNull();
      expect(screen.getByText("Modo: editar")).toBeInTheDocument();
    });

    it("remove o local confirmado", async () => {
      localStorage.setItem("aquaWatchSavedPlaces", JSON.stringify([praia]));
      renderApp();
      fireEvent.click(screen.getByText("Pedir remoção"));
      fireEvent.click(screen.getByText("Confirmar remoção"));
      expect(await screen.findByText(/^Locais:\s*$/)).toBeInTheDocument();
    });
  });
});
