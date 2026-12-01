import L from "leaflet";
import { RAIO_LOCAL_KM, classeSituacao } from "./situacaoLocal";

const SEVERIDADES = {
  NORMAL: { abbreviation: "N", className: "normal" },
  ATENCAO: { abbreviation: "A", className: "atencao" },
  ALERTA: { abbreviation: "AL", className: "alerta" },
  EMERGENCIA: { abbreviation: "E", className: "emergencia" },
};

const ORDEM_SEVERIDADE = ["NORMAL", "ATENCAO", "ALERTA", "EMERGENCIA"];

export function alertAreaPopup(station, alert) {
  const popup = document.createElement("div");
  const title = document.createElement("strong");
  title.textContent = `${alert.severidade_rotulo} — ${
    station.nome || `Estação ${station.codigo}`
  }`;
  popup.appendChild(title);

  const details = [
    [station.municipio, station.uf].filter(Boolean).join(" — "),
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

function stationIcon(severity) {
  const style = SEVERIDADES[severity] || SEVERIDADES.NORMAL;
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

export function clusterIcon(cluster) {
  const severity = cluster
    .getAllChildMarkers()
    .map((marker) => marker.options.severity)
    .reduce(
      (worst, current) =>
        ORDEM_SEVERIDADE.indexOf(current) > ORDEM_SEVERIDADE.indexOf(worst)
          ? current
          : worst,
      "NORMAL",
    );
  const style = SEVERIDADES[severity] || SEVERIDADES.NORMAL;
  const count = cluster.getChildCount();
  const size = clusterSize(count);
  return L.divIcon({
    className: `station-marker station-cluster station-marker-${style.className}`,
    html: `<span>${count}</span>`,
    iconSize: [size, size],
  });
}

export function stationMarker(station, onOpenStation, onSelectStation) {
  const coordinates = stationCoordinates(station);
  if (!coordinates) return null;

  const severity = station.severidade_rotulo || "Normal";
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
    icon: stationIcon(station.severidade),
    severity: station.severidade,
    title: `${name} — ${severity}`,
    alt: `${name}, severidade ${severity}`,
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
