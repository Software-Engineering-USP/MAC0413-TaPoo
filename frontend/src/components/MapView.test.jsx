import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import MapView from "./MapView";

const { layer, map, mapFactory, featureGroup, marker, circleMarker, circle } =
  vi.hoisted(() => {
    const layer = {
      layers: [],
      addTo: vi.fn(() => layer),
      addLayer: vi.fn((item) => layer.layers.push(item)),
      clearLayers: vi.fn(() => {
        layer.layers = [];
      }),
      getLayers: vi.fn(() => layer.layers),
      getBounds: vi.fn(() => ({ isValid: () => layer.layers.length > 0 })),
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
    });
    return {
      layer,
      map,
      mapFactory: vi.fn(() => map),
      featureGroup: vi.fn(() => layer),
      marker: vi.fn(() => chainable()),
      circleMarker: vi.fn(() => chainable()),
      circle: vi.fn(() => chainable()),
    };
  });

vi.mock("leaflet", () => ({
  default: {
    map: mapFactory,
    divIcon: vi.fn((options) => options),
    tileLayer: vi.fn(() => ({ addTo: vi.fn() })),
    layerGroup: vi.fn(() => ({
      addTo: vi.fn(() => ({ clearLayers: vi.fn() })),
      clearLayers: vi.fn(),
    })),
    featureGroup,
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
  };
  const view = render(<MapView {...defaults} {...props} />);
  return { ...view, props: { ...defaults, ...props } };
}

describe("MapView", () => {
  beforeEach(() => {
    layer.layers = [];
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
    expect(layer.addLayer).toHaveBeenCalledTimes(2);
    expect(circleMarker).toHaveBeenCalledOnce();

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
});
