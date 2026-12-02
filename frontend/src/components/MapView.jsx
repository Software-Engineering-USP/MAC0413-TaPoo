import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import L from "leaflet";
import "leaflet.markercluster";
import {
  listarAlertasAtivos,
  listarEstacoes,
  listarEstacoesProximas,
  obterEstacao,
  usaApiReal,
} from "../api/cliente";
import { rivers } from "../mapData";
import {
  MENSAGEM_SEM_LEITURAS,
  leiturasIntegradas,
  nomeProvedor,
} from "../leituras";
import useMinhaLocalizacao from "../hooks/useMinhaLocalizacao";
import useMapFullscreen from "../hooks/useMapFullscreen";
import usePickPlace from "../hooks/usePickPlace";
import { descreverUf, stateOptions } from "../ufs";
import {
  INTERVALO_ATUALIZACAO_MS,
  RAIO_LOCAL_KM,
  chaveLocal,
  classeSituacao,
  descreverSituacao,
} from "../situacaoLocal";

const stationSeverities = {
  NORMAL: { abbreviation: "N", className: "normal" },
  ATENCAO: { abbreviation: "A", className: "atencao" },
  ALERTA: { abbreviation: "AL", className: "alerta" },
  EMERGENCIA: { abbreviation: "E", className: "emergencia" },
};

// Sem leituras não há severidade a mostrar: marcador neutro (#244).
const stationSemLeituras = { abbreviation: "–", className: "sem-leituras" };

const RAIOS_BUSCA_PROXIMA_KM = [5, 10, 25, 50];
const ZOOM_MINHA_LOCALIZACAO = 13;

const ORDEM_SEVERIDADE = ["NORMAL", "ATENCAO", "ALERTA", "EMERGENCIA"];

// Cores das áreas sob alerta; as mesmas dos marcadores de estação.
const alertAreaColors = {
  ATENCAO: "#eab308",
  ALERTA: "#c2410c",
  EMERGENCIA: "#dc2626",
};

const alertAreaLegend = [
  ["ATENCAO", "Atenção"],
  ["ALERTA", "Alerta"],
  ["EMERGENCIA", "Emergência"],
];

function useIsDesktop() {
  const query = "(min-width: 768px)";
  const [isDesktop, setIsDesktop] = useState(
    () => window.matchMedia(query).matches,
  );
  useEffect(() => {
    const media = window.matchMedia(query);
    const update = () => setIsDesktop(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  return isDesktop;
}

function alertAreaPopup(station, alert) {
  const popup = document.createElement("div");
  const title = document.createElement("strong");
  title.textContent = `${alert.severidade_rotulo} — ${
    station.nome || `Estação ${station.codigo}`
  }`;
  popup.appendChild(title);
  [
    [station.municipio, station.uf].filter(Boolean).join(" — "),
    alert.mensagem,
    `Área estimada: raio de ${RAIO_LOCAL_KM} km em volta da estação.`,
  ]
    .filter(Boolean)
    .forEach((text) => {
      const row = document.createElement("div");
      row.textContent = text;
      popup.appendChild(row);
    });
  return popup;
}

function stationIcon(severity, integradas = true) {
  const style = integradas
    ? stationSeverities[severity] || stationSeverities.NORMAL
    : stationSemLeituras;
  return L.divIcon({
    className: `station-marker station-marker-${style.className}`,
    html: `<span aria-hidden="true">${style.abbreviation}</span>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
  });
}

function clusterSize(count) {
  if (count < 10) return 34;
  if (count < 100) return 40;
  return 46;
}

// O grupo herda a cor da estação mais grave entre as agrupadas, para um
// alerta não sumir dentro de um cluster de estações normais. Estações sem
// leituras integradas não têm severidade conhecida e ficam de fora; um grupo
// só delas usa o estilo neutro, em vez de parecer "Normal" (#244).
function clusterStyle(markers) {
  const severities = markers
    .filter((marker) => marker.options.integradas !== false)
    .map((marker) => marker.options.severity);
  if (severities.length === 0) return stationSemLeituras;
  const worst = severities.reduce(
    (pior, atual) =>
      ORDEM_SEVERIDADE.indexOf(atual) > ORDEM_SEVERIDADE.indexOf(pior)
        ? atual
        : pior,
    "NORMAL",
  );
  return stationSeverities[worst] || stationSeverities.NORMAL;
}

function clusterIcon(cluster) {
  const style = clusterStyle(cluster.getAllChildMarkers());
  const count = cluster.getChildCount();
  const size = clusterSize(count);
  return L.divIcon({
    className: `station-marker station-cluster station-marker-${style.className}`,
    html: `<span>${count}</span>`,
    iconSize: [size, size],
  });
}

function stationCoordinates(station) {
  const latitude = Number(station.latitude);
  const longitude = Number(station.longitude);
  const invalidCoordinates =
    !Number.isFinite(latitude) ||
    !Number.isFinite(longitude) ||
    latitude < -90 ||
    latitude > 90 ||
    longitude < -180 ||
    longitude > 180 ||
    (latitude === 0 && longitude === 0);

  return invalidCoordinates ? null : [latitude, longitude];
}

function stationSeverityLabel(station, integradas) {
  if (integradas) return station.severidade_rotulo || "Normal";
  const provedor = nomeProvedor(station);
  return provedor
    ? `${MENSAGEM_SEM_LEITURAS} (${provedor})`
    : MENSAGEM_SEM_LEITURAS;
}

function stationMarker(station, onOpenStation, onSelectStation) {
  const coordinates = stationCoordinates(station);
  if (!coordinates) return null;

  const integradas = leiturasIntegradas(station);
  const severity = stationSeverityLabel(station, integradas);
  const name = station.nome || `Estação ${station.codigo}`;
  const popup = document.createElement("div");
  const title = document.createElement("strong");
  title.textContent = name;
  popup.appendChild(title);

  const municipality = [station.municipio, station.uf]
    .filter(Boolean)
    .join(" — ");
  const details = [
    municipality,
    station.rio && `Rio: ${station.rio}`,
    `Situação: ${severity}`,
    station.alerta?.mensagem,
  ].filter(Boolean);
  details.forEach((detail) => {
    const row = document.createElement("div");
    row.textContent = detail;
    popup.appendChild(row);
  });

  const detailButton = document.createElement("button");
  detailButton.type = "button";
  detailButton.className = "station-popup-action";
  detailButton.textContent = "Ver detalhes da estação";
  detailButton.addEventListener("click", () => onOpenStation(station.codigo));
  popup.appendChild(detailButton);

  return L.marker(coordinates, {
    icon: stationIcon(station.severidade, integradas),
    severity: station.severidade,
    integradas,
    title: `${name} — ${severity}`,
    alt: integradas
      ? `${name}, severidade ${severity}`
      : `${name}, ${severity}`,
  })
    .bindPopup(popup)
    .on("click", () => onSelectStation?.(station));
}

const numberFormat = new Intl.NumberFormat("pt-BR");

function countStations(count, singular, plural) {
  return `${numberFormat.format(count)} ${count === 1 ? singular : plural}`;
}

function stationSearchSummary(total, shown, uf) {
  const area = uf ? `em ${uf}` : "no Brasil";
  if (total === 0) return `Nenhuma estação encontrada ${area}.`;
  if (shown === 0) {
    return `${countStations(total, "estação encontrada", "estações encontradas")} ${area}, mas nenhuma tem coordenadas válidas para exibir.`;
  }
  const withoutCoordinates = total - shown;
  if (withoutCoordinates > 0) {
    return `${countStations(shown, "estação exibida", "estações exibidas")} ${area}; ${numberFormat.format(withoutCoordinates)} sem coordenadas válidas.`;
  }
  return `${countStations(shown, "estação encontrada", "estações encontradas")} ${area}. Selecione um marcador para ver os detalhes.`;
}

function normalizeSearchText(value) {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLocaleLowerCase("pt-BR")
    .trim();
}

function findSavedPlaceMatch(query, savedPlaces) {
  const normalizedQuery = normalizeSearchText(query);
  const matches = savedPlaces.filter((place) =>
    normalizeSearchText(place.name).includes(normalizedQuery),
  );
  const exactMatches = matches.filter(
    (place) => normalizeSearchText(place.name) === normalizedQuery,
  );

  if (exactMatches.length === 1) {
    return { place: exactMatches[0], ambiguous: false };
  }
  if (exactMatches.length > 1 || matches.length > 1) {
    return { place: null, ambiguous: true };
  }
  return { place: matches[0] || null, ambiguous: false };
}

function nearbySearchMessage(stationCount, radiusKm, label) {
  if (stationCount === 0) {
    return `Nenhuma estação encontrada em até ${radiusKm} km de ${label}.`;
  }
  const count = new Intl.NumberFormat("pt-BR").format(stationCount);
  const stations =
    stationCount === 1 ? "estação encontrada" : "estações encontradas";
  return `${count} ${stations} em até ${radiusKm} km de ${label}.`;
}

function savedPlaceIcon(situacao) {
  return L.divIcon({
    className: `city-marker saved-place-marker situacao-${classeSituacao(situacao)}`,
    iconSize: [20, 20],
    iconAnchor: [10, 10],
  });
}

function escapeHtml(value) {
  return value.replace(/[&<>"']/g, (character) => {
    const entities = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    };
    return entities[character];
  });
}

function MapSearchControls({
  isSidebar,
  selectedUf,
  onUfChange,
  radiusKm,
  onRadiusChange,
  usaApi,
  searchIndicator,
  searchStatus,
  searchInputRef,
  searchQuery,
  onSearchChange,
  onSearch,
  onNearbySearch,
  isLocating,
  ufSuggestion,
  onChangeUf,
  children,
}) {
  return (
    <div
      className={`map-search-controls ${isSidebar ? "map-search-controls-sidebar" : ""}`}
    >
      <div className="map-state-filter mb-2 flex flex-wrap items-center gap-2 rounded-2xl bg-white px-3 py-2 text-xs shadow-lg">
        <label
          htmlFor="stateInput"
          className="shrink-0 font-semibold text-slate-600"
        >
          Estado das estações
        </label>
        <select
          id="stateInput"
          value={selectedUf}
          onChange={onUfChange}
          className="min-w-0 flex-1 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-800 focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-100"
        >
          {stateOptions.map(([uf, name]) => (
            <option key={uf} value={uf}>
              {name} ({uf})
            </option>
          ))}
        </select>

        {!usaApi && (
          <span
            className="demo-data-badge"
            title="Dados de demonstração: não representam alertas reais."
            aria-label="Dados de demonstração"
          >
            DEMO
          </span>
        )}
        <div className="map-radius-filter flex w-full items-center gap-2">
          <label
            htmlFor="radiusInput"
            className="shrink-0 font-semibold text-slate-600"
            title="Raio da busca por estações próximas"
          >
            Raio
          </label>
          <select
            id="radiusInput"
            value={radiusKm}
            onChange={onRadiusChange}
            aria-label="Raio da busca por estações próximas"
            className="rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-800 focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-100"
          >
            {RAIOS_BUSCA_PROXIMA_KM.map((radius) => (
              <option key={radius} value={radius}>
                {radius} km
              </option>
            ))}
          </select>
          <span className="text-slate-500">
            para “perto de mim” e locais salvos
          </span>
        </div>
      </div>
      <form
        role="search"
        className="map-search-form relative flex items-center"
        onSubmit={onSearch}
      >
        <i
          className={`fa-solid ${searchIndicator?.icon || "fa-magnifying-glass text-slate-400"} absolute left-3.5 text-sm`}
          title={searchIndicator ? searchStatus.message : undefined}
          aria-hidden="true"
        />
        <input
          ref={searchInputRef}
          type="text"
          value={searchQuery}
          onChange={(event) => onSearchChange(event.target.value)}
          aria-label="Buscar local salvo, estação por cidade, nome ou rio"
          placeholder="Local salvo, município, estação ou rio..."
          maxLength={100}
          className="w-full rounded-2xl border border-slate-200 bg-white py-3 pl-10 pr-28 text-sm shadow-lg transition placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-100"
        />
        <button
          type="button"
          onClick={onNearbySearch}
          disabled={isLocating}
          className="absolute right-20 rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-sky-700 disabled:cursor-wait disabled:opacity-60"
          title="Encontrar estações perto de mim"
          aria-label="Encontrar estações perto de mim"
        >
          <i
            className={`fa-solid ${isLocating ? "fa-spinner fa-spin" : "fa-location-arrow"} text-xs`}
            aria-hidden="true"
          />
        </button>
        <button
          type="submit"
          className="absolute right-2 rounded-xl bg-sky-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-800"
        >
          Buscar
        </button>
      </form>
      {(isSidebar ||
        ["loading", "error", "empty", "success"].includes(
          searchStatus.state,
        )) &&
        searchStatus.message && (
          <output
            className={`map-search-feedback map-search-feedback-${searchStatus.state}`}
            aria-live={searchStatus.state === "error" ? "assertive" : "polite"}
          >
            <i
              className={`fa-solid ${searchIndicator?.icon || "fa-circle-info"}`}
              aria-hidden="true"
            />
            {searchStatus.message}
          </output>
        )}
      {ufSuggestion && (
        <div className="map-uf-suggestion">
          <span>
            As estações perto de você são de {descreverUf(ufSuggestion)}.
          </span>
          <button type="button" onClick={() => onChangeUf(ufSuggestion)}>
            Ver {ufSuggestion} no mapa e nos alertas
          </button>
        </div>
      )}
      {children}
    </div>
  );
}

function MapOverlays({
  isFullscreen,
  onToggleFullscreen,
  localizacao,
  isLocating,
  userCenter,
  locationControlLabel,
  onLocationControl,
}) {
  return (
    <>
      <button
        type="button"
        className="map-fullscreen-toggle"
        onClick={onToggleFullscreen}
        aria-pressed={isFullscreen}
        aria-label={
          isFullscreen ? "Sair da tela cheia do mapa" : "Expandir mapa"
        }
        title={isFullscreen ? "Sair da tela cheia" : "Ver mapa em tela cheia"}
      >
        <i
          className={`fa-solid ${isFullscreen ? "fa-compress" : "fa-expand"}`}
          aria-hidden="true"
        />
        <span>{isFullscreen ? "Sair" : "Tela cheia"}</span>
      </button>
      <div
        className="alert-area-legend"
        aria-label="Legenda das áreas sob alerta"
      >
        <span className="alert-area-legend-title">
          Áreas sob alerta ({RAIO_LOCAL_KM} km)
        </span>
        {alertAreaLegend.map(([severity, label]) => (
          <span key={severity} className="alert-area-legend-item">
            <span
              className="alert-area-legend-swatch"
              style={{ background: alertAreaColors[severity] }}
              aria-hidden="true"
            />
            {label}
          </span>
        ))}
      </div>
      {localizacao.suportada && (
        <div className="map-location-control">
          {localizacao.erro && !isLocating && (
            <p className="map-location-error" role="alert">
              {localizacao.erro}
            </p>
          )}
          <div className="map-location-buttons">
            <button
              type="button"
              onClick={onLocationControl}
              aria-pressed={localizacao.ativa}
              title={locationControlLabel}
              aria-label={locationControlLabel}
              className={localizacao.ativa ? "is-active" : ""}
            >
              <i
                className={`fa-solid ${localizacao.ativa && !userCenter ? "fa-spinner fa-spin" : "fa-location-crosshairs"}`}
                aria-hidden="true"
              />
            </button>
            {localizacao.ativa && (
              <button
                type="button"
                onClick={localizacao.desativar}
                title="Desligar minha localização"
                aria-label="Desligar minha localização"
              >
                <i className="fa-solid fa-xmark" aria-hidden="true" />
              </button>
            )}
          </div>
        </div>
      )}
    </>
  );
}

function PickPlaceBanner({ onCancel, inline = false }) {
  // Com a busca sobre o mapa (celular, tela cheia), o aviso entra logo abaixo dela,
  // no mesmo bloco, e não a cobre. Com a busca na barra lateral, fica sobre o mapa.
  return (
    <output
      className={`map-pick-place-banner ${inline ? "map-pick-place-banner-inline" : ""}`}
    >
      <i className="fa-solid fa-location-dot" aria-hidden="true" />
      <span>Clique no mapa onde fica o local que você quer salvar.</span>
      <button type="button" onClick={onCancel}>
        Cancelar
      </button>
    </output>
  );
}

function SearchControlsPlacement({ isSidebar, searchSlot, children }) {
  return isSidebar ? createPortal(children, searchSlot) : children;
}

export default function MapView({
  mapRef,
  mapViewRef,
  savedPlaces,
  situacoes,
  searchInputRef,
  searchQuery,
  onSearchChange,
  onSearch,
  onOpenStation,
  onSelectStation,
  searchSlot,
  selectedUf,
  onUfChange,
  nearbyRequest,
  isPickingPlace = false,
  onPickPlace,
  onCancelPickPlace,
  pickedPlace = null,
}) {
  const mapContainerRef = useRef(null);
  const stationLayerRef = useRef(null);
  // Centro e raio da busca por proximidade; some ao voltar para a UF.
  const nearbyLayerRef = useRef(null);
  // Posição do usuário; continua no mapa ao trocar de UF ou buscar.
  const userLocationLayerRef = useRef(null);
  const lastNearbyRef = useRef(null);
  const centerOnFixRef = useRef(false);
  const alertAreaLayerRef = useRef(null);
  const isDesktop = useIsDesktop();
  const [isMapFullscreen, setIsMapFullscreen] = useMapFullscreen(mapRef);
  const searchInSidebar = isDesktop && Boolean(searchSlot) && !isMapFullscreen;
  const stationRequestRef = useRef(null);
  const [searchStatus, setSearchStatus] = useState({
    message: "",
    state: "empty",
  });
  const localizacao = useMinhaLocalizacao();
  const [radiusKm, setRadiusKm] = useState(RAIOS_BUSCA_PROXIMA_KM[0]);
  const [isLocating, setIsLocating] = useState(false);
  const [ufSuggestion, setUfSuggestion] = useState(null);
  const searchIndicator =
    searchStatus.message &&
    {
      loading: {
        icon: "fa-spinner fa-spin text-sky-700",
      },
      error: { icon: "fa-circle-exclamation text-red-600" },
      empty: {
        icon: "fa-circle-info text-amber-600",
      },
    }[searchStatus.state];

  useEffect(() => {
    const mobileBreakpoint = window.matchMedia("(max-width: 767px)");
    const mapInstance = L.map(mapContainerRef.current, {
      center: [-23.5613, -46.7303],
      zoom: 14,
      zoomControl: false,
      scrollWheelZoom: !mobileBreakpoint.matches,
    });

    const syncScrollWheelZoom = () => {
      if (mobileBreakpoint.matches) {
        mapInstance.scrollWheelZoom.disable();
      } else {
        mapInstance.scrollWheelZoom.enable();
      }
    };
    window.addEventListener("resize", syncScrollWheelZoom);

    mapRef.current = mapInstance;

    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(mapInstance);

    const riverLayer = L.layerGroup().addTo(mapInstance);
    alertAreaLayerRef.current = L.layerGroup().addTo(mapInstance);
    stationLayerRef.current = L.markerClusterGroup({
      chunkedLoading: true,
      showCoverageOnHover: false,
      spiderfyOnMaxZoom: true,
      disableClusteringAtZoom: 13,
      maxClusterRadius: 50,
      iconCreateFunction: clusterIcon,
    }).addTo(mapInstance);
    nearbyLayerRef.current = L.layerGroup().addTo(mapInstance);
    userLocationLayerRef.current = L.layerGroup().addTo(mapInstance);

    rivers.forEach((river) => {
      L.polyline(river.coordinates, {
        color: "#0284c7",
        weight: 3,
        opacity: 0.9,
        lineCap: "round",
      })
        .addTo(riverLayer)
        .bindTooltip(river.name, {
          permanent: true,
          sticky: true,
          direction: "center",
          className: "river-label",
        })
        .bindPopup(
          `<strong>${river.name}</strong><br><a href="https://www.openstreetmap.org/${river.osmId}" target="_blank" rel="noopener noreferrer">OpenStreetMap waterway</a>`,
        );
    });

    mapInstance.whenReady(() => mapInstance.invalidateSize());

    return () => {
      window.removeEventListener("resize", syncScrollWheelZoom);
      stationRequestRef.current?.abort();
      stationLayerRef.current = null;
      nearbyLayerRef.current = null;
      userLocationLayerRef.current = null;
      alertAreaLayerRef.current = null;
      mapRef.current = null;
      mapInstance.remove();
    };
  }, [mapRef]);

  const loadStations = async (uf, query) => {
    stationRequestRef.current?.abort();
    lastNearbyRef.current = null;
    setUfSuggestion(null);
    const request = new AbortController();
    stationRequestRef.current = request;
    setSearchStatus({
      message: query
        ? `Buscando “${query}” em ${uf}...`
        : `Carregando estações de ${uf}...`,
      state: "loading",
    });

    try {
      const stations = await listarEstacoes({
        texto: query || undefined,
        uf,
        apenasTelemetricas: true,
        signal: request.signal,
      });
      if (request.signal.aborted) return;

      const layer = stationLayerRef.current;
      if (!layer) return;

      const markers = stations
        .map((station) =>
          stationMarker(station, onOpenStation, onSelectStation),
        )
        .filter(Boolean);
      layer.clearLayers();
      nearbyLayerRef.current?.clearLayers();
      layer.addLayers(markers);

      const bounds = layer.getBounds();
      if (bounds.isValid()) {
        mapRef.current?.fitBounds(bounds, { padding: [40, 40], maxZoom: 11 });
      }

      setSearchStatus({
        message: stationSearchSummary(stations.length, markers.length, uf),
        state: markers.length > 0 ? "success" : "empty",
      });
      if (query) searchInputRef.current?.blur();
    } catch (error) {
      if (error.name === "AbortError") return;
      setSearchStatus({
        message: `Não foi possível carregar as estações: ${error.message}`,
        state: "error",
      });
    }
  };

  // Mostra as estações da UF assim que o mapa abre e a cada troca de UF;
  // a busca por texto só refina dentro da UF escolhida.
  const loadStationsRef = useRef(loadStations);
  loadStationsRef.current = loadStations;
  useEffect(() => {
    void loadStationsRef.current(selectedUf, "");
  }, [selectedUf]);

  const handleSearch = async (event) => {
    event.preventDefault();
    stationRequestRef.current?.abort();
    setIsLocating(false);

    const query = searchQuery.trim();
    onSelectStation?.(null);
    const savedPlaceMatch =
      query.length >= 2
        ? findSavedPlaceMatch(query, savedPlaces)
        : { place: null, ambiguous: false };

    if (savedPlaceMatch.place) {
      const place = savedPlaceMatch.place;
      stationLayerRef.current?.clearLayers();
      nearbyLayerRef.current?.clearLayers();
      onSearch(event);
      setSearchStatus({
        message: `Mapa centralizado em “${place.name}”.`,
        state: "success",
      });
      return;
    }

    if (savedPlaceMatch.ambiguous) {
      stationLayerRef.current?.clearLayers();
      nearbyLayerRef.current?.clearLayers();
      setSearchStatus({
        message:
          "Há mais de um local salvo com esse trecho. Escolha um na lista de locais salvos ou digite o nome completo.",
        state: "error",
      });
      return;
    }

    stationLayerRef.current?.clearLayers();
    nearbyLayerRef.current?.clearLayers();

    if (query.length === 0) {
      await loadStations(selectedUf, "");
      return;
    }

    if (query.length < 2) {
      setSearchStatus({
        message: "Informe ao menos 2 caracteres para pesquisar.",
        state: "error",
      });
      searchInputRef.current?.focus();
      return;
    }

    await loadStations(selectedUf, query);
  };

  // Estações em volta de um ponto: a posição do usuário ou um local salvo.
  const searchNearby = async (
    center,
    { label, isUser = false, radius = radiusKm },
  ) => {
    // A busca mais recente vence: uma posição ainda pendente de "Perto de mim"
    // não deve disparar outra busca por cima desta.
    setIsLocating(false);
    stationRequestRef.current?.abort();
    const request = new AbortController();
    stationRequestRef.current = request;
    lastNearbyRef.current = { center, label, isUser };
    onSelectStation?.(null);
    setUfSuggestion(null);
    stationLayerRef.current?.clearLayers();
    nearbyLayerRef.current?.clearLayers();
    setSearchStatus({
      message: `Buscando estações em até ${radius} km de ${label}…`,
      state: "loading",
    });

    try {
      const stations = await listarEstacoesProximas({
        lat: center[0],
        lon: center[1],
        raioKm: radius,
        signal: request.signal,
      });
      if (request.signal.aborted) return;

      const layer = stationLayerRef.current;
      const nearbyLayer = nearbyLayerRef.current;
      const map = mapRef.current;
      if (!layer || !nearbyLayer || !map) return;

      nearbyLayer.addLayer(
        L.circle(center, {
          radius: radius * 1000,
          color: "#0284c7",
          weight: 1.5,
          dashArray: "6 6",
          fill: false,
          interactive: false,
        }),
      );
      if (!isUser) {
        nearbyLayer.addLayer(
          L.circleMarker(center, {
            radius: 7,
            color: "#ffffff",
            weight: 3,
            fillColor: "#0f172a",
            fillOpacity: 1,
          }).bindPopup(label),
        );
      }

      const markers = [];
      stations.forEach((station) => {
        const marker = stationMarker(station, onOpenStation, onSelectStation);
        if (!marker) return;
        marker.bindTooltip(`${station.distancia_km} km`, {
          direction: "top",
          offset: [0, -14],
        });
        markers.push(marker);
      });
      layer.addLayers(markers);
      map.fitBounds(L.latLng(center).toBounds(radius * 2000), {
        padding: [40, 40],
      });

      setSearchStatus({
        message: nearbySearchMessage(markers.length, radius, label),
        state: markers.length === 0 ? "empty" : "success",
      });
      // A estação mais próxima indica em que UF a pessoa está.
      const nearestUf = stations.find((station) => station.uf)?.uf;
      if (isUser && nearestUf && nearestUf !== selectedUf) {
        setUfSuggestion(nearestUf);
      }
      searchInputRef.current?.blur();
    } catch (error) {
      if (error.name === "AbortError") return;
      setSearchStatus({
        message: `Não foi possível carregar as estações próximas: ${error.message}`,
        state: "error",
      });
    }
  };
  const searchNearbyRef = useRef(searchNearby);
  searchNearbyRef.current = searchNearby;

  const userCenter = localizacao.posicao && [
    localizacao.posicao.lat,
    localizacao.posicao.lon,
  ];

  const handleNearbySearch = () => {
    searchInputRef.current?.setCustomValidity("");
    onSearchChange("");

    if (!localizacao.suportada) {
      setSearchStatus({
        message: "Este navegador não oferece suporte à localização.",
        state: "error",
      });
      return;
    }
    if (userCenter) {
      void searchNearby(userCenter, { label: "sua localização", isUser: true });
      return;
    }
    // A busca roda quando a primeira posição chegar (efeito abaixo).
    setIsLocating(true);
    localizacao.ativar();
    setSearchStatus({ message: "Obtendo sua localização…", state: "loading" });
  };

  useEffect(() => {
    if (!isLocating) return;
    if (localizacao.posicao) {
      setIsLocating(false);
      const { lat, lon } = localizacao.posicao;
      void searchNearbyRef.current([lat, lon], {
        label: "sua localização",
        isUser: true,
      });
    } else if (localizacao.erro) {
      setIsLocating(false);
      setSearchStatus({ message: localizacao.erro, state: "error" });
    }
  }, [isLocating, localizacao.posicao, localizacao.erro]);

  // Locais salvos pedem a busca pelo App ("Estações próximas").
  useEffect(() => {
    if (!nearbyRequest) return;
    void searchNearbyRef.current(nearbyRequest.center, {
      label: nearbyRequest.label,
    });
  }, [nearbyRequest]);

  const handleRadiusChange = (event) => {
    const radius = Number(event.target.value);
    setRadiusKm(radius);
    const last = lastNearbyRef.current;
    if (last) void searchNearby(last.center, { ...last, radius });
  };

  const changeUf = (uf) => {
    stationRequestRef.current?.abort();
    lastNearbyRef.current = null;
    setUfSuggestion(null);
    onUfChange(uf);
    onSelectStation?.(null);
    setIsLocating(false);
    stationLayerRef.current?.clearLayers();
    nearbyLayerRef.current?.clearLayers();
    searchInputRef.current?.setCustomValidity("");
    onSearchChange("");
  };

  const handleUfChange = (event) => changeUf(event.target.value);

  // Desenha a posição do usuário (ponto e círculo de precisão) a cada leitura.
  useEffect(() => {
    const layer = userLocationLayerRef.current;
    if (!layer) return;
    layer.clearLayers();
    const posicao = localizacao.posicao;
    if (!posicao) return;

    const center = [posicao.lat, posicao.lon];
    if (posicao.precisao > 0) {
      layer.addLayer(
        L.circle(center, {
          radius: posicao.precisao,
          color: "#0284c7",
          weight: 1,
          fillColor: "#0284c7",
          fillOpacity: 0.12,
          interactive: false,
        }),
      );
    }
    layer.addLayer(
      L.circleMarker(center, {
        radius: 8,
        color: "#ffffff",
        weight: 3,
        fillColor: "#0284c7",
        fillOpacity: 1,
      }).bindPopup("Sua localização"),
    );
    if (centerOnFixRef.current) {
      centerOnFixRef.current = false;
      const map = mapRef.current;
      map?.setView(center, Math.max(map.getZoom(), ZOOM_MINHA_LOCALIZACAO));
    }
  }, [localizacao.posicao, mapRef]);

  const handleLocationControl = () => {
    if (!localizacao.ativa) {
      centerOnFixRef.current = true;
      localizacao.ativar();
      return;
    }
    const map = mapRef.current;
    if (userCenter && map) {
      map.setView(userCenter, Math.max(map.getZoom(), ZOOM_MINHA_LOCALIZACAO));
    }
  };

  let locationControlLabel = "Mostrar minha localização no mapa";
  if (localizacao.ativa) {
    locationControlLabel = userCenter
      ? "Centralizar o mapa na minha localização"
      : "Obtendo sua localização…";
  }

  // Pinta, em todo o país, a área em volta de cada estação com alerta ativo.
  // O raio é o mesmo usado para a situação dos locais salvos.
  useEffect(() => {
    const coordinatesByStation = new Map();
    let controller = null;

    const draw = async () => {
      controller?.abort();
      controller = new AbortController();
      const { signal } = controller;
      try {
        const alerts = (await listarAlertasAtivos({ signal })).filter(
          (alert) => alertAreaColors[alert.severidade],
        );
        const areas = await Promise.all(
          alerts.map(async (alert) => {
            const codigo = alert.codigo_estacao;
            if (!coordinatesByStation.has(codigo)) {
              try {
                coordinatesByStation.set(
                  codigo,
                  await obterEstacao(codigo, { signal }),
                );
              } catch (error) {
                if (error.name === "AbortError") throw error;
                coordinatesByStation.set(codigo, null);
              }
            }
            const station = coordinatesByStation.get(codigo);
            const center = station && stationCoordinates(station);
            return center ? { alert, station, center } : null;
          }),
        );
        const layer = alertAreaLayerRef.current;
        if (signal.aborted || !layer) return;

        layer.clearLayers();
        // Menos graves primeiro, para a emergência ficar por cima.
        areas
          .filter(Boolean)
          .reverse()
          .forEach(({ alert, station, center }) => {
            const color = alertAreaColors[alert.severidade];
            L.circle(center, {
              radius: RAIO_LOCAL_KM * 1000,
              color,
              weight: 1.5,
              fillColor: color,
              fillOpacity: alert.severidade === "EMERGENCIA" ? 0.28 : 0.18,
            })
              .bindPopup(alertAreaPopup(station, alert))
              .addTo(layer);
          });
      } catch (error) {
        if (error.name !== "AbortError") {
          console.error("Unable to draw alert areas.", error);
        }
      }
    };

    void draw();
    const interval = window.setInterval(draw, INTERVALO_ATUALIZACAO_MS);
    return () => {
      window.clearInterval(interval);
      controller?.abort();
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return undefined;

    const markers = savedPlaces.map((place) => {
      const situacao = situacoes[chaveLocal(place)];

      return L.marker(place.center, {
        icon: savedPlaceIcon(situacao),
      })
        .addTo(map)
        .bindTooltip(escapeHtml(place.name), {
          permanent: true,
          direction: "top",
          offset: [0, -8],
          className: "city-label",
        })
        .bindPopup(
          `<strong>${escapeHtml(place.name)}</strong><br>${descreverSituacao(situacao)}<br><small>Maior severidade entre as estações da ANA próximas.</small>`,
        );
    });

    return () => {
      markers.forEach((marker) => {
        if (map.hasLayer(marker)) map.removeLayer(marker);
      });
    };
  }, [mapRef, savedPlaces, situacoes]);

  usePickPlace(mapRef, {
    isPickingPlace,
    pickedPlace,
    onPickPlace,
    onCancelPickPlace,
  });

  return (
    <main
      ref={mapViewRef}
      className={`app-main mobile-map-view flex-1 h-full relative z-0 bg-[#eaf4f8] ${isMapFullscreen ? "map-fullscreen" : ""} ${isPickingPlace ? "picking-place" : ""}`}
    >
      <SearchControlsPlacement
        isSidebar={searchInSidebar}
        searchSlot={searchSlot}
      >
        <MapSearchControls
          isSidebar={searchInSidebar}
          selectedUf={selectedUf}
          onUfChange={handleUfChange}
          radiusKm={radiusKm}
          onRadiusChange={handleRadiusChange}
          usaApi={usaApiReal}
          searchIndicator={searchIndicator}
          searchStatus={searchStatus}
          searchInputRef={searchInputRef}
          searchQuery={searchQuery}
          onSearchChange={onSearchChange}
          onSearch={handleSearch}
          onNearbySearch={handleNearbySearch}
          isLocating={isLocating}
          ufSuggestion={ufSuggestion}
          onChangeUf={changeUf}
        >
          {isPickingPlace && !searchInSidebar && (
            <PickPlaceBanner onCancel={onCancelPickPlace} inline />
          )}
        </MapSearchControls>
      </SearchControlsPlacement>
      <MapOverlays
        isFullscreen={isMapFullscreen}
        onToggleFullscreen={() =>
          setIsMapFullscreen((fullscreen) => !fullscreen)
        }
        localizacao={localizacao}
        isLocating={isLocating}
        userCenter={userCenter}
        locationControlLabel={locationControlLabel}
        onLocationControl={handleLocationControl}
      />
      {isPickingPlace && searchInSidebar && (
        <PickPlaceBanner onCancel={onCancelPickPlace} />
      )}
      <div
        ref={mapContainerRef}
        className="interactive-map"
        role="application"
        aria-label="Mapa interativo de estações hidrológicas e locais salvos"
      />
    </main>
  );
}
