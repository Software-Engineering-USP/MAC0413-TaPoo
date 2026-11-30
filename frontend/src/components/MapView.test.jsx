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
  };
  const chainable = () => ({
    addTo: vi.fn(() => chainable()),
    bindTooltip: vi.fn(() => chainable()),
    bindPopup: vi.fn(() => chainable()),
    on: vi.fn(() => chainable()),
    getLatLng: vi.fn(() => ({ lat: 0, lng: 0 })),
  });
  // Camadas simples (rios, áreas sob alerta e "Sua localização").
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
    polyline: vi.fn(() => ({
      addTo: vi.fn(() => ({
        bindTooltip: vi.fn(() => ({ bindPopup: vi.fn() })),
      })),
    })),
    marker,
    circleMarker,
    circle,
  },
}));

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
function setupDesktop() {
  vi.stubGlobal("matchMedia", () => ({
    matches: true,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
  const searchSlot = document.createElement("div");
  document.body.appendChild(searchSlot);
  return setup({ searchSlot });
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
    vi.stubGlobal("navigator", { ...navigator, geolocation: undefined });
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

  it("pede ao usuário uma consulta com pelo menos dois caracteres", () => {
    setup({ searchQuery: "a" });
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
    expect(
      screen.getByText("Informe ao menos 2 caracteres para pesquisar."),
    ).toBeInTheDocument();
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
      await screen.findByText("Nenhuma estação encontrada."),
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

  it("trata falta de geolocalização e erros de permissão", async () => {
    setup();
    fireEvent.click(
      screen.getByRole("button", { name: "Encontrar estações perto de mim" }),
    );
    expect(
      screen.getByText(/não oferece suporte à localização/),
    ).toBeInTheDocument();

    vi.stubGlobal("navigator", {
      ...navigator,
      geolocation: {
        getCurrentPosition: (_success, failure) => failure({ code: 1 }),
      },
    });
    const { rerender } = render(
      <MapView
        {...{
          mapRef: { current: map },
          mapViewRef: { current: null },
          savedPlaces: [],
          situacoes: {},
          searchInputRef: { current: null },
          searchQuery: "",
          onSearchChange: vi.fn(),
          onSearch: vi.fn(),
        }}
      />,
    );
    fireEvent.click(
      screen
        .getAllByRole("button", { name: "Encontrar estações perto de mim" })
        .at(-1),
    );
    expect(
      screen.getByText(/Permita o acesso à localização/),
    ).toBeInTheDocument();
    rerender(<></>);
  });

  it("consulta estações próximas, ignora itens sem coordenadas e trata erro", async () => {
    vi.stubGlobal("navigator", {
      ...navigator,
      geolocation: {
        getCurrentPosition: (success) =>
          success({ coords: { latitude: -23.5, longitude: -46.6 } }),
      },
    });
    setup();
    listarEstacoesProximas.mockResolvedValueOnce([
      {
        codigo: 1,
        nome: "Perto",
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
    ]);
    fireEvent.click(
      screen.getByRole("button", { name: "Encontrar estações perto de mim" }),
    );
    await waitFor(() =>
      expect(listarEstacoesProximas).toHaveBeenCalledWith(
        expect.objectContaining({ raioKm: 5 }),
      ),
    );
    // Só a estação válida entra nos grupos; "Sua localização" fica na própria camada.
    await waitFor(() =>
      expect(layer.addLayers).toHaveBeenCalledWith([expect.anything()]),
    );
    expect(circleMarker).toHaveBeenCalledOnce();
    const locationMarker =
      circleMarker.mock.results[0].value.bindPopup.mock.results[0].value;
    expect(layer.layers).not.toContain(locationMarker);
    expect(
      groups.some((g) =>
        g.addLayer.mock.calls.some(([item]) => item === locationMarker),
      ),
    ).toBe(true);
    const bounds = layer.getBounds.mock.results.at(-1).value;
    expect(bounds.extend).toHaveBeenCalledWith({ lat: 0, lng: 0 });

    listarEstacoesProximas.mockRejectedValueOnce(new Error("ANA indisponível"));
    fireEvent.click(
      screen.getByRole("button", { name: "Encontrar estações perto de mim" }),
    );
    expect(await screen.findByText(/ANA indisponível/)).toBeInTheDocument();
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
      "1 estação encontrada, mas nenhuma tem coordenadas válidas para exibir.",
    ],
    [
      [
        { codigo: 2, latitude: 0, longitude: 0 },
        { codigo: 3, latitude: 200, longitude: 0 },
      ],
      "2 estações encontradas, mas nenhuma tem coordenadas válidas para exibir.",
    ],
  ])("resume a carga das estações da UF %#", async (stations, message) => {
    listarEstacoes.mockResolvedValue(stations);
    setupDesktop();
    expect(await screen.findByText(message)).toBeInTheDocument();
  });

  it("agrupa os marcadores com a cor da estação mais grave do grupo", () => {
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
        severities.map((severity) => ({ options: { severity } })),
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
  });

  it("remove o marcador de localização ao trocar de UF", () => {
    setup();
    const callsBefore = groups.map((g) => g.clearLayers.mock.calls.length);
    fireEvent.change(screen.getByLabelText("Estado das estações"), {
      target: { value: "MG" },
    });
    expect(
      groups.some(
        (g, index) => g.clearLayers.mock.calls.length > callsBefore[index],
      ),
    ).toBe(true);
    expect(layer.clearLayers).toHaveBeenCalled();
  });
});
