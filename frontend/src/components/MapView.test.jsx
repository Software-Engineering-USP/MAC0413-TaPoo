import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import MapView from "./MapView";

const {
  layer,
  groups,
  group,
  map,
  mapFactory,
  markerClusterGroup,
  marker,
  circleMarker,
  circle,
} = vi.hoisted(() => {
  const layer = {
    layers: [],
    addTo: vi.fn(() => layer),
    remove: vi.fn(() => layer),
    addLayer: vi.fn((item) => layer.layers.push(item)),
    addLayers: vi.fn((items) => layer.layers.push(...items)),
    clearLayers: vi.fn(() => {
      layer.layers = [];
    }),
    getLayers: vi.fn(() => layer.layers),
    getBounds: vi.fn(() => ({
      isValid: () => layer.layers.length > 0,
      extend: vi.fn(),
    })),
  };
  const map = {
    scrollWheelZoom: { disable: vi.fn(), enable: vi.fn() },
    invalidateSize: vi.fn(),
    whenReady: vi.fn((callback) => callback()),
    remove: vi.fn(),
    fitBounds: vi.fn(),
    hasLayer: vi.fn(() => true),
    removeLayer: vi.fn(),
    setView: vi.fn(),
    getZoom: vi.fn(() => 10),
    on: vi.fn(),
    off: vi.fn(),
    closePopup: vi.fn(),
  };
  const chainable = () => ({
    addTo: vi.fn(() => chainable()),
    bindTooltip: vi.fn(() => chainable()),
    bindPopup: vi.fn(() => chainable()),
    on: vi.fn(() => chainable()),
    getLatLng: vi.fn(() => ({ lat: 0, lng: 0 })),
  });
  // Camadas simples, na ordem de criação: rios, áreas sob alerta,
  // busca por proximidade e posição do usuário.
  const groups = [];
  const group = () => {
    const created = {
      addTo: vi.fn(() => created),
      addLayer: vi.fn(),
      clearLayers: vi.fn(),
    };
    groups.push(created);
    return created;
  };
  return {
    layer,
    groups,
    group,
    map,
    mapFactory: vi.fn(() => map),
    markerClusterGroup: vi.fn(() => layer),
    marker: vi.fn(() => chainable()),
    circleMarker: vi.fn(() => chainable()),
    circle: vi.fn(() => chainable()),
  };
});

vi.mock("leaflet.markercluster", () => ({}));

vi.mock("leaflet", () => ({
  default: {
    map: mapFactory,
    divIcon: vi.fn((options) => options),
    tileLayer: vi.fn(() => ({ addTo: vi.fn() })),
    layerGroup: group,
    markerClusterGroup,
    marker,
    circleMarker,
    circle,
    latLng: vi.fn((center) => ({ toBounds: (size) => ({ center, size }) })),
  },
}));

const { localizacao } = vi.hoisted(() => ({ localizacao: { current: null } }));

vi.mock("../hooks/useMinhaLocalizacao", () => ({
  default: () => localizacao.current,
}));

function estadoLocalizacao(overrides = {}) {
  return {
    suportada: true,
    ativa: false,
    posicao: null,
    erro: "",
    ativar: vi.fn(),
    desativar: vi.fn(),
    ...overrides,
  };
}

// Ordem de criação das camadas no MapView: áreas de alerta, próximas, localização.
const NEARBY = 1;
const USER_LOCATION = 2;

const {
  listarAlertasAtivos,
  listarEstacoes,
  listarEstacoesProximas,
  obterEstacao,
} = vi.hoisted(() => ({
  listarAlertasAtivos: vi.fn(() => Promise.resolve([])),
  listarEstacoes: vi.fn(),
  listarEstacoesProximas: vi.fn(),
  obterEstacao: vi.fn(),
}));

vi.mock("../api/cliente", () => ({
  listarAlertasAtivos,
  listarEstacoes,
  listarEstacoesProximas,
  obterEstacao,
  usaApiReal: true,
}));

function setup(props = {}) {
  const defaults = {
    mapRef: { current: null },
    mapViewRef: { current: null },
    savedPlaces: [],
    situacoes: {},
    searchInputRef: { current: null },
    searchQuery: "",
    onSearchChange: vi.fn(),
    onSearch: vi.fn(),
    onOpenStation: vi.fn(),
    onSelectStation: vi.fn(),
    selectedUf: "SP",
    onUfChange: vi.fn(),
  };
  const view = render(<MapView {...defaults} {...props} />);
  return { ...view, props: { ...defaults, ...props } };
}

// No desktop o resumo da busca aparece na barra lateral, inclusive o de sucesso.
function setupDesktop(props = {}) {
  vi.stubGlobal("matchMedia", () => ({
    matches: true,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
  const searchSlot = document.createElement("div");
  document.body.appendChild(searchSlot);
  return { ...setup({ ...props, searchSlot }), searchSlot };
}

describe("MapView", () => {
  beforeEach(() => {
    layer.layers = [];
    groups.length = 0;
    vi.clearAllMocks();
    listarAlertasAtivos.mockResolvedValue([]);
    vi.stubGlobal("matchMedia", () => ({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
    localizacao.current = estadoLocalizacao({ suportada: false });
  });

  it("cria mapa, filtros e remove listeners/mapa ao desmontar", () => {
    const { unmount } = setup();
    expect(mapFactory).toHaveBeenCalledWith(
      expect.any(HTMLDivElement),
      expect.objectContaining({ center: [-23.5613, -46.7303], zoom: 14 }),
    );
    expect(screen.getByLabelText("Estado das estações")).toHaveValue("SP");
    expect(screen.getByRole("application")).toHaveAccessibleName(
      "Mapa interativo de estações hidrológicas e locais salvos",
    );
    unmount();
    expect(map.remove).toHaveBeenCalledOnce();
  });

  it("mantém os marcadores quando a busca tem menos de dois caracteres", async () => {
    listarEstacoes.mockResolvedValue([
      { codigo: 1, latitude: -23.5, longitude: -46.6 },
    ]);
    setup({ searchQuery: "a" });
    await waitFor(() => expect(layer.addLayers).toHaveBeenCalledOnce());
    layer.clearLayers.mockClear();

    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
    expect(
      screen.getByText("Informe ao menos 2 caracteres para pesquisar."),
    ).toBeInTheDocument();
    expect(layer.clearLayers).not.toHaveBeenCalled();
  });

  it("abre a tela cheia, move a busca para o mapa e fecha com Escape", async () => {
    const { searchSlot } = setupDesktop();
    const main = screen.getByRole("main");

    expect(searchSlot.querySelector(".map-search-controls")).not.toBeNull();
    map.invalidateSize.mockClear();
    fireEvent.click(screen.getByRole("button", { name: "Expandir mapa" }));

    expect(main).toHaveClass("map-fullscreen");
    expect(main.querySelector(".map-search-controls")).not.toBeNull();
    expect(searchSlot.querySelector(".map-search-controls")).toBeNull();
    expect(
      screen.getByRole("button", { name: "Sair da tela cheia do mapa" }),
    ).toHaveAttribute("aria-pressed", "true");
    await waitFor(() => expect(map.invalidateSize).toHaveBeenCalledTimes(1));

    fireEvent.keyDown(window, { key: "Enter" });
    expect(main).toHaveClass("map-fullscreen");

    const preventedEscape = new KeyboardEvent("keydown", {
      key: "Escape",
      bubbles: true,
      cancelable: true,
    });
    preventedEscape.preventDefault();
    fireEvent(window, preventedEscape);
    expect(main).toHaveClass("map-fullscreen");

    map.invalidateSize.mockClear();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(main).not.toHaveClass("map-fullscreen");
    expect(searchSlot.querySelector(".map-search-controls")).not.toBeNull();
    expect(
      screen.getByRole("button", { name: "Expandir mapa" }),
    ).toHaveAttribute("aria-pressed", "false");
    await waitFor(() => expect(map.invalidateSize).toHaveBeenCalledTimes(1));

    map.invalidateSize.mockClear();
    fireEvent.click(screen.getByRole("button", { name: "Expandir mapa" }));
    await waitFor(() => expect(map.invalidateSize).toHaveBeenCalledTimes(1));
    map.invalidateSize.mockClear();
    fireEvent.click(
      screen.getByRole("button", { name: "Sair da tela cheia do mapa" }),
    );
    expect(main).not.toHaveClass("map-fullscreen");
    await waitFor(() => expect(map.invalidateSize).toHaveBeenCalledTimes(1));
  });

  it("encontra locais salvos sem diferenciar acentos", async () => {
    listarEstacoes.mockResolvedValue([]);
    const { props } = setupDesktop({
      searchQuery: "Sao",
      savedPlaces: [{ name: "São Paulo", center: [-23.5, -46.6], zoom: 12 }],
    });

    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));

    expect(props.onSearch).toHaveBeenCalledOnce();
    expect(
      await screen.findByText("Mapa centralizado em “São Paulo”."),
    ).toBeInTheDocument();
  });

  it("preserva marcadores ao centralizar um local salvo", async () => {
    listarEstacoes.mockResolvedValue([
      { codigo: 1, latitude: -23.5, longitude: -46.6 },
    ]);
    const { props } = setupDesktop({
      searchQuery: "Casa",
      savedPlaces: [{ name: "Casa", center: [-23.5, -46.6], zoom: 12 }],
    });
    await waitFor(() => expect(layer.addLayers).toHaveBeenCalledOnce());
    layer.clearLayers.mockClear();

    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));

    expect(props.onSearch).toHaveBeenCalledOnce();
    expect(layer.clearLayers).not.toHaveBeenCalled();
  });

  it("busca estações quando o trecho também corresponde a vários locais salvos", async () => {
    listarEstacoes.mockResolvedValue([
      { codigo: 1, latitude: -23.5, longitude: -46.6 },
    ]);
    const { props } = setupDesktop({
      searchQuery: "Casa",
      savedPlaces: [
        { name: "Casa de campo", center: [-23.5, -46.6] },
        { name: "Casa da praia", center: [-22.9, -43.2] },
      ],
    });

    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));

    await waitFor(() =>
      expect(listarEstacoes).toHaveBeenLastCalledWith(
        expect.objectContaining({ texto: "Casa", uf: "SP" }),
      ),
    );
    expect(
      await screen.findByText(/Há mais de um local salvo com esse trecho/),
    ).toBeInTheDocument();
    expect(props.onSearch).not.toHaveBeenCalled();
  });

  it("esconde o sucesso no mapa mobile e o mostra em tela cheia", async () => {
    listarEstacoes.mockResolvedValue([
      { codigo: 1, latitude: -23.5, longitude: -46.6 },
    ]);
    setup();
    const feedback =
      "1 estação encontrada em SP. Selecione um marcador para ver os detalhes.";
    await waitFor(() => expect(layer.addLayers).toHaveBeenCalledOnce());
    expect(screen.queryByText(feedback)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Expandir mapa" }));
    expect(await screen.findByText(feedback)).toBeInTheDocument();
  });

  it("mantém o resultado de sucesso visível quando a busca sai da barra lateral", async () => {
    const { searchSlot } = setupDesktop({
      searchQuery: "Casa",
      savedPlaces: [{ name: "Casa", center: [-23.5, -46.6], zoom: 12 }],
    });
    expect(searchSlot.querySelector(".map-search-controls")).not.toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Expandir mapa" }));
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));

    expect(
      await screen.findByText("Mapa centralizado em “Casa”."),
    ).toBeInTheDocument();
  });

  it("abre a tela cheia, move a busca para o mapa e fecha com Escape", async () => {
    const { searchSlot } = setupDesktop();
    const main = screen.getByRole("main");

    expect(searchSlot.querySelector(".map-search-controls")).not.toBeNull();
    map.invalidateSize.mockClear();
    fireEvent.click(screen.getByRole("button", { name: "Expandir mapa" }));

    expect(main).toHaveClass("map-fullscreen");
    expect(main.querySelector(".map-search-controls")).not.toBeNull();
    expect(searchSlot.querySelector(".map-search-controls")).toBeNull();
    expect(
      screen.getByRole("button", { name: "Sair da tela cheia do mapa" }),
    ).toHaveAttribute("aria-pressed", "true");
    await waitFor(() => expect(map.invalidateSize).toHaveBeenCalledTimes(1));

    fireEvent.keyDown(window, { key: "Enter" });
    expect(main).toHaveClass("map-fullscreen");

    map.invalidateSize.mockClear();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(main).not.toHaveClass("map-fullscreen");
    expect(searchSlot.querySelector(".map-search-controls")).not.toBeNull();
    expect(
      screen.getByRole("button", { name: "Expandir mapa" }),
    ).toHaveAttribute("aria-pressed", "false");
    await waitFor(() => expect(map.invalidateSize).toHaveBeenCalledTimes(1));

    map.invalidateSize.mockClear();
    fireEvent.click(screen.getByRole("button", { name: "Expandir mapa" }));
    await waitFor(() => expect(map.invalidateSize).toHaveBeenCalledTimes(1));
    map.invalidateSize.mockClear();
    fireEvent.click(
      screen.getByRole("button", { name: "Sair da tela cheia do mapa" }),
    );
    expect(main).not.toHaveClass("map-fullscreen");
    await waitFor(() => expect(map.invalidateSize).toHaveBeenCalledTimes(1));
  });

  it("encontra locais salvos sem diferenciar acentos", async () => {
    listarEstacoes.mockResolvedValue([]);
    const { props } = setupDesktop({
      searchQuery: "Sao",
      savedPlaces: [{ name: "São Paulo", center: [-23.5, -46.6], zoom: 12 }],
    });

    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));

    expect(props.onSearch).toHaveBeenCalledOnce();
    expect(
      await screen.findByText("Mapa centralizado em “São Paulo”."),
    ).toBeInTheDocument();
  });

  it("avisa quando o trecho corresponde a vários locais salvos", async () => {
    const { props } = setupDesktop({
      searchQuery: "Casa",
      savedPlaces: [
        { name: "Casa de campo", center: [-23.5, -46.6] },
        { name: "Casa da praia", center: [-22.9, -43.2] },
      ],
    });

    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));

    expect(
      await screen.findByText(/Há mais de um local salvo com esse trecho/),
    ).toBeInTheDocument();
    expect(props.onSearch).not.toHaveBeenCalled();
  });

  it("mantém o resultado de sucesso visível quando a busca sai da barra lateral", async () => {
    const { searchSlot } = setupDesktop({
      searchQuery: "Casa",
      savedPlaces: [{ name: "Casa", center: [-23.5, -46.6], zoom: 12 }],
    });
    expect(searchSlot.querySelector(".map-search-controls")).not.toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Expandir mapa" }));
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));

    expect(
      await screen.findByText("Mapa centralizado em “Casa”."),
    ).toBeInTheDocument();
  });

  it("esconde e mostra as estações, lembrando a escolha", () => {
    localStorage.removeItem("aquaWatchEstacoesOcultas");
    const { unmount } = setup();
    const toggle = screen.getByRole("checkbox", { name: "Mostrar estações" });
    expect(toggle).toBeChecked();

    fireEvent.click(toggle);
    expect(toggle).not.toBeChecked();
    expect(layer.remove).toHaveBeenCalledOnce();
    expect(localStorage.getItem("aquaWatchEstacoesOcultas")).toBe("true");
    unmount();

    setup();
    expect(
      screen.getByRole("checkbox", { name: "Mostrar estações" }),
    ).not.toBeChecked();
    localStorage.removeItem("aquaWatchEstacoesOcultas");
  });

  it("volta a mostrar as estações ao buscar por texto", async () => {
    localStorage.setItem("aquaWatchEstacoesOcultas", "true");
    listarEstacoes.mockResolvedValue([]);
    setup({ searchQuery: "Tietê" });
    const toggle = screen.getByRole("checkbox", { name: "Mostrar estações" });
    expect(toggle).not.toBeChecked();

    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
    await waitFor(() => expect(toggle).toBeChecked());
    expect(localStorage.getItem("aquaWatchEstacoesOcultas")).toBeNull();
  });

  it("consulta estações por texto/UF e trata lista vazia e falha da API", async () => {
    const { props, rerender } = setup({ searchQuery: "Tietê" });
    listarEstacoes.mockResolvedValueOnce([]);
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
    await waitFor(() =>
      expect(listarEstacoes).toHaveBeenCalledWith(
        expect.objectContaining({ texto: "Tietê", uf: "SP" }),
      ),
    );
    expect(
      await screen.findByText("Nenhuma estação encontrada em SP."),
    ).toBeInTheDocument();

    listarEstacoes.mockRejectedValueOnce(new Error("serviço fora do ar"));
    rerender(<MapView {...props} searchQuery="Pinheiros" />);
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
    expect(await screen.findByText(/serviço fora do ar/)).toBeInTheDocument();
  });

  it("exibe marcadores válidos e resume coordenadas ausentes", async () => {
    setup({ searchQuery: "rio" });
    listarEstacoes.mockResolvedValueOnce([
      { codigo: 1, nome: "Estação segura", latitude: -23.5, longitude: -46.6 },
      { codigo: 2, nome: "Sem coordenadas", latitude: 0, longitude: 0 },
    ]);
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
    await waitFor(() => expect(marker).toHaveBeenCalledOnce());
    expect(map.fitBounds).toHaveBeenCalledOnce();
  });

  it("avisa a troca de UF e recarrega as estações da UF recebida", async () => {
    listarEstacoes.mockResolvedValue([]);
    const { props, rerender } = setup();
    await waitFor(() =>
      expect(listarEstacoes).toHaveBeenCalledWith(
        expect.objectContaining({ uf: "SP" }),
      ),
    );
    fireEvent.change(screen.getByLabelText("Estado das estações"), {
      target: { value: "RJ" },
    });
    expect(props.onUfChange).toHaveBeenCalledWith("RJ");

    rerender(<MapView {...props} selectedUf="RJ" />);
    expect(screen.getByLabelText("Estado das estações")).toHaveValue("RJ");
    await waitFor(() =>
      expect(listarEstacoes).toHaveBeenLastCalledWith(
        expect.objectContaining({ uf: "RJ" }),
      ),
    );
  });

  it("limpa os marcadores quando o estado muda", () => {
    setup();
    fireEvent.change(screen.getByLabelText("Estado das estações"), {
      target: { value: "RJ" },
    });
    expect(layer.clearLayers).toHaveBeenCalled();
  });

  describe("apontar no mapa um local novo", () => {
    it("usa o ponto clicado, sai com Cancelar ou Escape e remove o listener", () => {
      const onPickPlace = vi.fn();
      const onCancelPickPlace = vi.fn();
      const { rerender, props, container } = setup({
        isPickingPlace: true,
        onPickPlace,
        onCancelPickPlace,
      });

      expect(
        screen.getByText(/Clique no mapa onde fica o local/),
      ).toBeInTheDocument();
      expect(container.querySelector("main")).toHaveClass("picking-place");

      const [, handleClick] = map.on.mock.calls.find(
        ([event]) => event === "click",
      );
      handleClick({ latlng: { lat: -23.1, lng: -46.2 } });
      expect(map.closePopup).toHaveBeenCalled();
      expect(onPickPlace).toHaveBeenCalledWith({ lat: -23.1, lng: -46.2 }, 10);

      fireEvent.click(screen.getByRole("button", { name: "Cancelar" }));
      fireEvent.keyDown(document, { key: "Escape" });
      expect(onCancelPickPlace).toHaveBeenCalledTimes(2);

      rerender(<MapView {...props} isPickingPlace={false} />);
      expect(map.off).toHaveBeenCalledWith("click", handleClick);
      expect(screen.queryByText(/Clique no mapa onde fica/)).toBeNull();
      fireEvent.keyDown(document, { key: "Escape" });
      expect(onCancelPickPlace).toHaveBeenCalledTimes(2);
    });

    it("Esc em tela cheia sai só da escolha, sem fechar a tela cheia", () => {
      const onCancelPickPlace = vi.fn();
      setupDesktop({ isPickingPlace: true, onCancelPickPlace });
      const main = screen.getByRole("main");
      fireEvent.click(screen.getByRole("button", { name: "Expandir mapa" }));

      fireEvent.keyDown(document, { key: "Escape" });

      expect(onCancelPickPlace).toHaveBeenCalledTimes(1);
      expect(main).toHaveClass("map-fullscreen");
    });

    it("põe o aviso embaixo da busca quando ela está sobre o mapa", () => {
      // Celular: a busca fica sobre o mapa, e o aviso entra no mesmo bloco.
      const { unmount } = setup({ isPickingPlace: true });
      const noCelular = screen
        .getByText(/Clique no mapa onde fica/)
        .closest("output");
      expect(noCelular).toHaveClass("map-pick-place-banner-inline");
      expect(noCelular.closest(".map-search-controls")).not.toBeNull();
      unmount();

      // Desktop: a busca vai para a barra lateral, e o aviso fica sobre o mapa.
      const { searchSlot } = setupDesktop({ isPickingPlace: true });
      const aviso = () =>
        screen.getByText(/Clique no mapa onde fica/).closest("output");
      expect(aviso()).not.toHaveClass("map-pick-place-banner-inline");
      expect(aviso().parentElement).toBe(screen.getByRole("main"));
      expect(searchSlot.querySelector(".map-pick-place-banner")).toBeNull();

      // Em tela cheia a busca volta para o mapa, e o aviso vai junto com ela.
      fireEvent.click(screen.getByRole("button", { name: "Expandir mapa" }));
      expect(aviso()).toHaveClass("map-pick-place-banner-inline");
      expect(aviso().closest(".map-search-controls")).not.toBeNull();
    });

    it("marca o ponto escolhido até o diálogo fechar", () => {
      const { rerender, props } = setup({ pickedPlace: [-23.1, -46.2] });
      expect(marker).toHaveBeenCalledWith(
        [-23.1, -46.2],
        expect.objectContaining({
          icon: expect.objectContaining({
            className: expect.stringContaining("picked-place-marker"),
          }),
        }),
      );

      map.removeLayer.mockClear();
      rerender(<MapView {...props} pickedPlace={null} />);
      expect(map.removeLayer).toHaveBeenCalled();
    });
  });

  it("renderiza rótulos escapados para locais salvos", () => {
    setup({
      savedPlaces: [
        { name: "<script>alert(1)</script>", center: [-23.5, -46.6] },
      ],
      situacoes: {},
    });
    expect(marker).toHaveBeenCalled();
  });

  it("desenha áreas sob alerta para estações com coordenadas", async () => {
    listarAlertasAtivos.mockResolvedValueOnce([
      {
        codigo_estacao: 101,
        severidade: "EMERGENCIA",
        severidade_rotulo: "Emergência",
        mensagem: "Nível crítico",
      },
      {
        codigo_estacao: 102,
        severidade: "ALERTA",
        severidade_rotulo: "Alerta",
        mensagem: "Chuva intensa",
      },
    ]);
    obterEstacao
      .mockResolvedValueOnce({
        codigo: 101,
        nome: "Estação Crítica",
        municipio: "São Paulo",
        uf: "SP",
        latitude: -23.55,
        longitude: -46.63,
      })
      .mockResolvedValueOnce({
        codigo: 102,
        nome: "Estação Alerta",
        municipio: "Campinas",
        uf: "SP",
        latitude: -22.9,
        longitude: -47.06,
      });

    setup();
    await waitFor(() => expect(circle).toHaveBeenCalledTimes(2));
  });
  it("marca estações sem leituras integradas com um marcador neutro", async () => {
    listarEstacoes.mockResolvedValue([
      {
        codigo: 1,
        nome: "Estação ANA",
        latitude: -23.5,
        longitude: -46.6,
        severidade: "NORMAL",
        provedor_leituras: "ANA",
        leituras_integradas: true,
      },
      {
        codigo: 2,
        nome: "SÃO PAULO_Pinheiros",
        latitude: -23.56,
        longitude: -46.7,
        severidade: "NORMAL",
        severidade_rotulo: "Normal",
        provedor_leituras: "CEMADEN",
        leituras_integradas: false,
      },
    ]);
    setupDesktop();
    await waitFor(() => expect(marker).toHaveBeenCalledTimes(2));

    const [, ana] = marker.mock.calls[0];
    const [, cemaden] = marker.mock.calls[1];
    expect(ana.icon.className).toContain("station-marker-normal");
    expect(cemaden.icon.className).toContain("station-marker-sem-leituras");
    expect(cemaden.title).toBe(
      "SÃO PAULO_Pinheiros — Leituras ainda não integradas (Cemaden)",
    );
    // Os grupos ignoram a estação sem leituras ao calcular a severidade.
    expect(ana.integradas).toBe(true);
    expect(cemaden.integradas).toBe(false);
  });

  it("exibe todas as estações da UF, sem amostragem", async () => {
    const stations = Array.from({ length: 250 }, (_, index) => ({
      codigo: index + 1,
      nome: `Estação ${index + 1}`,
      latitude: -23 - index / 1000,
      longitude: -46 - index / 1000,
      severidade: "NORMAL",
    }));
    listarEstacoes.mockResolvedValue(stations);
    setupDesktop();
    expect(
      await screen.findByText(
        "250 estações encontradas em SP. Selecione um marcador para ver os detalhes.",
      ),
    ).toBeInTheDocument();
    expect(marker).toHaveBeenCalledTimes(250);
    expect(layer.addLayers).toHaveBeenCalledWith(
      expect.arrayContaining([expect.anything()]),
    );
    expect(layer.layers).toHaveLength(250);
  });

  it.each([
    [
      [{ codigo: 1, latitude: -23.5, longitude: -46.6 }],
      "1 estação encontrada em SP. Selecione um marcador para ver os detalhes.",
    ],
    [
      [
        { codigo: 1, latitude: -23.5, longitude: -46.6 },
        { codigo: 2, latitude: 0, longitude: 0 },
      ],
      "1 estação exibida em SP; 1 sem coordenadas válidas.",
    ],
    [
      [{ codigo: 2, latitude: 0, longitude: 0 }],
      "1 estação encontrada em SP, mas nenhuma tem coordenadas válidas para exibir.",
    ],
    [
      [
        { codigo: 2, latitude: 0, longitude: 0 },
        { codigo: 3, latitude: 200, longitude: 0 },
      ],
      "2 estações encontradas em SP, mas nenhuma tem coordenadas válidas para exibir.",
    ],
  ])("resume a carga das estações da UF %#", async (stations, message) => {
    listarEstacoes.mockResolvedValue(stations);
    setupDesktop();
    expect(await screen.findByText(message)).toBeInTheDocument();
  });

  it("agrupa os marcadores com a cor da estação mais grave do grupo", () => {
    const SEM_LEITURAS = Symbol("sem leituras");
    setup();
    expect(markerClusterGroup).toHaveBeenCalledOnce();
    const options = markerClusterGroup.mock.calls[0][0];
    expect(options).toEqual(
      expect.objectContaining({
        chunkedLoading: true,
        showCoverageOnHover: false,
      }),
    );

    const cluster = (severities, count = severities.length) => ({
      getAllChildMarkers: () =>
        severities.map((severity) =>
          severity === SEM_LEITURAS
            ? { options: { severity: "NORMAL", integradas: false } }
            : { options: { severity } },
        ),
      getChildCount: () => count,
    });

    const grave = options.iconCreateFunction(
      cluster(["NORMAL", "EMERGENCIA", "ATENCAO"]),
    );
    expect(grave.className).toContain("station-marker-emergencia");
    expect(grave.html).toBe("<span>3</span>");
    expect(grave.iconSize).toEqual([34, 34]);

    const medio = options.iconCreateFunction(
      cluster(["ATENCAO", "NORMAL"], 42),
    );
    expect(medio.className).toContain("station-marker-atencao");
    expect(medio.iconSize).toEqual([40, 40]);

    const semSituacao = options.iconCreateFunction(
      cluster([undefined, "DESCONHECIDA"], 1500),
    );
    expect(semSituacao.className).toContain("station-marker-normal");
    expect(semSituacao.iconSize).toEqual([46, 46]);

    // Estações sem leituras integradas não entram na severidade do grupo.
    const misto = options.iconCreateFunction(
      cluster([SEM_LEITURAS, "ATENCAO", SEM_LEITURAS]),
    );
    expect(misto.className).toContain("station-marker-atencao");

    // Grupo só de estações sem leituras: situação desconhecida, estilo neutro.
    const semLeituras = options.iconCreateFunction(
      cluster([SEM_LEITURAS, SEM_LEITURAS]),
    );
    expect(semLeituras.className).toContain("station-marker-sem-leituras");
    expect(semLeituras.className).not.toContain("station-marker-normal");
    expect(semLeituras.html).toBe("<span>2</span>");
  });

  it("limpa a busca por proximidade ao trocar de UF, mas mantém a posição", () => {
    setup();
    const nearbyBefore = groups[NEARBY].clearLayers.mock.calls.length;
    const userBefore = groups[USER_LOCATION].clearLayers.mock.calls.length;
    fireEvent.change(screen.getByLabelText("Estado das estações"), {
      target: { value: "MG" },
    });
    expect(groups[NEARBY].clearLayers.mock.calls.length).toBeGreaterThan(
      nearbyBefore,
    );
    expect(groups[USER_LOCATION].clearLayers).toHaveBeenCalledTimes(userBefore);
    expect(layer.clearLayers).toHaveBeenCalled();
  });

  describe("localização e estações próximas", () => {
    const posicao = { lat: -23.5, lon: -46.6, precisao: 120 };
    const proximas = [
      {
        codigo: 1,
        nome: "Perto",
        uf: "RJ",
        latitude: -23.51,
        longitude: -46.61,
        distancia_km: 1.2,
      },
      {
        codigo: 2,
        nome: "Inválida",
        latitude: 0,
        longitude: 0,
        distancia_km: 2,
      },
    ];
    const pertoDeMim = () =>
      fireEvent.click(
        screen.getByRole("button", { name: "Encontrar estações perto de mim" }),
      );

    it("sem suporte, avisa e não mostra o controle de localização", () => {
      setup();
      pertoDeMim();
      expect(
        screen.getByText("Este navegador não oferece suporte à localização."),
      ).toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: /minha localização/ }),
      ).toBeNull();
    });

    it("liga a localização e busca em volta da primeira posição", async () => {
      listarEstacoesProximas.mockResolvedValue(proximas);
      const ativar = vi.fn();
      localizacao.current = estadoLocalizacao({ ativar });
      const { props, rerender } = setupDesktop();
      pertoDeMim();
      expect(ativar).toHaveBeenCalledOnce();
      expect(screen.getByText("Obtendo sua localização…")).toBeInTheDocument();
      expect(listarEstacoesProximas).not.toHaveBeenCalled();

      localizacao.current = estadoLocalizacao({ ativa: true, posicao });
      rerender(<MapView {...props} />);

      expect(
        await screen.findByText(
          "1 estação encontrada em até 5 km de sua localização.",
        ),
      ).toBeInTheDocument();
      expect(listarEstacoesProximas).toHaveBeenCalledWith(
        expect.objectContaining({ lat: -23.5, lon: -46.6, raioKm: 5 }),
      );
      // Só a estação válida entra nos grupos.
      expect(layer.addLayers).toHaveBeenLastCalledWith([expect.anything()]);
      expect(circle).toHaveBeenCalledWith(
        [-23.5, -46.6],
        expect.objectContaining({ radius: 5000, dashArray: "6 6" }),
      );
      expect(map.fitBounds).toHaveBeenLastCalledWith(
        { center: [-23.5, -46.6], size: 10000 },
        expect.anything(),
      );
      // Posição do usuário: círculo de precisão e ponto, na própria camada.
      expect(circle).toHaveBeenCalledWith(
        [-23.5, -46.6],
        expect.objectContaining({ radius: 120 }),
      );
      expect(groups[USER_LOCATION].addLayer).toHaveBeenCalledTimes(2);

      // A estação mais próxima é do RJ, mas o mapa está em SP.
      expect(
        screen.getByText(
          "As estações perto de você são de Rio de Janeiro (RJ).",
        ),
      ).toBeInTheDocument();
      fireEvent.click(
        screen.getByRole("button", { name: "Ver RJ no mapa e nos alertas" }),
      );
      expect(props.onUfChange).toHaveBeenCalledWith("RJ");
      expect(screen.queryByText(/perto de você são de/)).toBeNull();
    });

    it("com a posição conhecida, busca na hora, troca o raio e trata erro", async () => {
      listarEstacoesProximas.mockResolvedValue([]);
      localizacao.current = estadoLocalizacao({ ativa: true, posicao });
      setupDesktop();
      const raio = () =>
        screen.getByLabelText("Raio da busca por estações próximas");

      fireEvent.change(raio(), { target: { value: "25" } });
      expect(listarEstacoesProximas).not.toHaveBeenCalled();

      pertoDeMim();
      expect(
        await screen.findByText(
          "Nenhuma estação encontrada em até 25 km de sua localização.",
        ),
      ).toBeInTheDocument();

      fireEvent.change(raio(), { target: { value: "50" } });
      await waitFor(() =>
        expect(listarEstacoesProximas).toHaveBeenLastCalledWith(
          expect.objectContaining({ raioKm: 50 }),
        ),
      );
      expect(screen.queryByText(/perto de você são de/)).toBeNull();

      listarEstacoesProximas.mockRejectedValueOnce(
        new Error("ANA indisponível"),
      );
      pertoDeMim();
      expect(await screen.findByText(/ANA indisponível/)).toBeInTheDocument();
    });

    it("mostra o erro de permissão quando a posição não chega", () => {
      localizacao.current = estadoLocalizacao();
      const { props, rerender } = setup();
      pertoDeMim();

      localizacao.current = estadoLocalizacao({
        erro: "Permita o acesso à localização para ver onde você está no mapa.",
      });
      rerender(<MapView {...props} />);
      expect(
        screen.getAllByText(/Permita o acesso à localização/),
      ).toHaveLength(2);
      expect(listarEstacoesProximas).not.toHaveBeenCalled();
    });

    it("busca em volta de um local salvo pedido pelo App", async () => {
      listarEstacoesProximas.mockResolvedValue(proximas);
      localizacao.current = estadoLocalizacao();
      const { props, rerender } = setupDesktop();
      rerender(
        <MapView
          {...props}
          nearbyRequest={{ center: [-22.9, -43.2], label: "Casa", key: 1 }}
        />,
      );
      expect(
        await screen.findByText("1 estação encontrada em até 5 km de Casa."),
      ).toBeInTheDocument();
      expect(listarEstacoesProximas).toHaveBeenCalledWith(
        expect.objectContaining({ lat: -22.9, lon: -43.2 }),
      );
      // O centro vira marcador; local salvo não sugere trocar de UF.
      expect(circleMarker).toHaveBeenCalledWith(
        [-22.9, -43.2],
        expect.anything(),
      );
      expect(screen.queryByText(/perto de você são de/)).toBeNull();
    });

    it("não deixa a posição pendente substituir a busca de um local salvo", async () => {
      listarEstacoesProximas.mockResolvedValue(proximas);
      localizacao.current = estadoLocalizacao();
      const { props, rerender } = setupDesktop();
      pertoDeMim();
      expect(screen.getByText("Obtendo sua localização…")).toBeInTheDocument();

      const pedido = { center: [-22.9, -43.2], label: "Casa", key: 1 };
      rerender(<MapView {...props} nearbyRequest={pedido} />);
      expect(
        await screen.findByText("1 estação encontrada em até 5 km de Casa."),
      ).toBeInTheDocument();

      // A posição chega depois: não deve iniciar outra busca.
      localizacao.current = estadoLocalizacao({ ativa: true, posicao });
      rerender(<MapView {...props} nearbyRequest={pedido} />);
      expect(
        await screen.findByText("1 estação encontrada em até 5 km de Casa."),
      ).toBeInTheDocument();
      expect(listarEstacoesProximas).toHaveBeenCalledOnce();
      expect(
        screen.getByRole("button", { name: "Encontrar estações perto de mim" }),
      ).toBeEnabled();
    });

    it("não deixa a posição pendente substituir uma busca por texto", async () => {
      listarEstacoes.mockResolvedValue([]);
      localizacao.current = estadoLocalizacao();
      const { props, rerender } = setup({ searchQuery: "Tietê" });
      pertoDeMim();
      fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
      await waitFor(() =>
        expect(listarEstacoes).toHaveBeenCalledWith(
          expect.objectContaining({ texto: "Tietê" }),
        ),
      );

      localizacao.current = estadoLocalizacao({ ativa: true, posicao });
      rerender(<MapView {...props} />);
      expect(
        await screen.findByText("Nenhuma estação encontrada em SP."),
      ).toBeInTheDocument();
      expect(listarEstacoesProximas).not.toHaveBeenCalled();
    });

    it("liga, centraliza e desliga a localização pelo controle do mapa", () => {
      const ativar = vi.fn();
      localizacao.current = estadoLocalizacao({ ativar });
      const { props, rerender } = setup();

      fireEvent.click(
        screen.getByRole("button", {
          name: "Mostrar minha localização no mapa",
        }),
      );
      expect(ativar).toHaveBeenCalledOnce();

      localizacao.current = estadoLocalizacao({ ativa: true });
      rerender(<MapView {...props} />);
      expect(
        screen.getByRole("button", { name: "Obtendo sua localização…" }),
      ).toHaveAttribute("aria-pressed", "true");

      // Primeira posição depois de ligar: o mapa vai até ela.
      const desativar = vi.fn();
      localizacao.current = estadoLocalizacao({
        ativa: true,
        posicao,
        desativar,
      });
      rerender(<MapView {...props} />);
      expect(map.setView).toHaveBeenCalledWith([-23.5, -46.6], 13);

      map.setView.mockClear();
      fireEvent.click(
        screen.getByRole("button", {
          name: "Centralizar o mapa na minha localização",
        }),
      );
      expect(map.setView).toHaveBeenCalledWith([-23.5, -46.6], 13);

      fireEvent.click(
        screen.getByRole("button", { name: "Desligar minha localização" }),
      );
      expect(desativar).toHaveBeenCalledOnce();
    });

    it("mostra o erro da localização junto ao controle", () => {
      localizacao.current = estadoLocalizacao({
        erro: "A localização demorou demais. Tente novamente.",
      });
      setup();
      expect(screen.getByRole("alert")).toHaveTextContent(
        "A localização demorou demais.",
      );
    });
  });
});
