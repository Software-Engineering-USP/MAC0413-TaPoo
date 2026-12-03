import L from "leaflet";
import {
  MENSAGEM_SEM_LEITURAS,
  leiturasIntegradas,
  nomeProvedor,
} from "./leituras";
import { RAIO_LOCAL_KM, classeSituacao } from "./situacaoLocal";

const SEVERIDADES = {
  NORMAL: { abbreviation: "N", className: "normal" },
  ATENCAO: { abbreviation: "A", className: "atencao" },
  ALERTA: { abbreviation: "AL", className: "alerta" },
  EMERGENCIA: { abbreviation: "E", className: "emergencia" },
};

// Sem leituras não há severidade a mostrar: marcador neutro (#244).
const SEM_LEITURAS = { abbreviation: "-", className: "sem-leituras" };

const ORDEM_SEVERIDADE = ["NORMAL", "ATENCAO", "ALERTA", "EMERGENCIA"];

export function alertAreaPopup(station, alert) {
  const popup = document.createElement("div");
  const title = document.createElement("strong");
  title.textContent = `${alert.severidade_rotulo} - ${
    station.nome || `Estação ${station.codigo}`
  }`;
  popup.appendChild(title);

  const details = [
    [station.municipio, station.uf].filter(Boolean).join(" - "),
    alert.mensagem,
    `Área estimada: raio de ${RAIO_LOCAL_KM} km em volta da estação.`,
  ];
  details.filter(Boolean).forEach((text) => {
    const row = document.createElement("div");
    row.textContent = text;
    popup.appendChild(row);
  });
  return popup;
}

export function stationCoordinates(station) {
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

function stationIcon(severity, integradas = true) {
  const style = integradas
    ? SEVERIDADES[severity] || SEVERIDADES.NORMAL
    : SEM_LEITURAS;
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
  if (severities.length === 0) return SEM_LEITURAS;
  const worst = severities.reduce(
    (pior, atual) =>
      ORDEM_SEVERIDADE.indexOf(atual) > ORDEM_SEVERIDADE.indexOf(pior)
        ? atual
        : pior,
    "NORMAL",
  );
  return SEVERIDADES[worst] || SEVERIDADES.NORMAL;
}

export function clusterIcon(cluster) {
  const style = clusterStyle(cluster.getAllChildMarkers());
  const count = cluster.getChildCount();
  const size = clusterSize(count);
  return L.divIcon({
    className: `station-marker station-cluster station-marker-${style.className}`,
    html: `<span>${count}</span>`,
    iconSize: [size, size],
  });
}

function stationSeverityLabel(station, integradas) {
  if (integradas) return station.severidade_rotulo || "Normal";
  const provedor = nomeProvedor(station);
  return provedor
    ? `${MENSAGEM_SEM_LEITURAS} (${provedor})`
    : MENSAGEM_SEM_LEITURAS;
}

export function stationMarker(station, onOpenStation, onSelectStation) {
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
    .join(" - ");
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
    title: `${name} - ${severity}`,
    alt: integradas
      ? `${name}, severidade ${severity}`
      : `${name}, ${severity}`,
  })
    .bindPopup(popup)
    .on("click", () => onSelectStation?.(station));
}

export function savedPlaceIcon(situacao) {
  return L.divIcon({
    className: `city-marker saved-place-marker situacao-${classeSituacao(situacao)}`,
    iconSize: [20, 20],
    iconAnchor: [10, 10],
  });
}

export function escapeHtml(value) {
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
