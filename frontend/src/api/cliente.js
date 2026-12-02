import {
  mockGetMonthlyRain,
  mockGetMunicipalitySituation,
  mockGetStation,
  mockGetStationLimits,
  mockGetMetadata,
  mockHealth,
  mockListActiveAlerts,
  mockListNearbyStations,
  mockListStationAlertHistory,
  mockListStations,
  mockListStationMeasurements,
  mockCadastrar,
  mockEntrar,
  mockObterConta,
  mockEncerrarSessao,
  mockListNotificationPreferences,
  mockSaveNotificationPreference,
  mockListarLocais,
  mockCriarLocal,
  mockAtualizarLocal,
  mockRemoverLocal,
} from "./mocks";
import { ApiError } from "./erros";

export { ApiError } from "./erros";

function removeTrailingSlashes(value) {
  let end = value.length;
  while (end > 0 && value[end - 1] === "/") end -= 1;
  return value.slice(0, end);
}

const API_URL = removeTrailingSlashes(
  import.meta.env.VITE_API_URL?.trim() || "http://localhost:8000",
);
const USA_MOCKS = import.meta.env.VITE_USAR_MOCKS === "true";

export const usaApiReal = !USA_MOCKS;

let callbackSessaoExpirada = null;

/** Registra o callback que encerra a sessão quando uma rota autenticada retorna 401. */
export function registrarCallbackSessaoExpirada(callback) {
  callbackSessaoExpirada = callback;
  return () => {
    if (callbackSessaoExpirada === callback) callbackSessaoExpirada = null;
  };
}

function formatApiDetail(detail) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => item?.msg)
      .filter(Boolean)
      .join(" ");
  }
  return null;
}

function montarUrl(path, params = {}) {
  const baseUrl = API_URL.startsWith("/")
    ? `${window.location.origin}${API_URL}/`
    : `${API_URL}/`;
  const url = new URL(path.replace(/^\/+/, ""), baseUrl);
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null) {
      url.searchParams.set(key, String(value));
    }
  });
  return url;
}

async function erroDaResposta(response) {
  let detail;
  try {
    detail = formatApiDetail((await response.json()).detail);
  } catch {
    // Mantém a mensagem HTTP se a resposta não tiver JSON válido.
  }
  return new ApiError(
    detail || `A API retornou um erro (HTTP ${response.status}).`,
    response.status,
  );
}

async function requisitarJson(
  path,
  { params = {}, signal, method = "GET", body, token } = {},
) {
  const url = montarUrl(path, params);
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new ApiError(
      "Não foi possível falar com o servidor. Verifique sua conexão.",
      0,
    );
  }

  if (!response.ok) {
    if (response.status === 401 && token) {
      callbackSessaoExpirada?.(token);
    }
    throw await erroDaResposta(response);
  }

  return response.status === 204 ? null : response.json();
}

function getJson(path, options) {
  return requisitarJson(path, options);
}

function sendJson(path, options) {
  return requisitarJson(path, options);
}

/** GET /health */
export function verificarSaude({ signal } = {}) {
  return usaApiReal ? getJson("/health", { signal }) : mockHealth({ signal });
}

/** GET /metadados */
export function obterMetadados({ signal } = {}) {
  return usaApiReal
    ? getJson("/metadados", { signal })
    : mockGetMetadata({ signal });
}

/** GET /estacoes */
export function listarEstacoes({
  texto,
  uf,
  tipo,
  apenasTelemetricas = false,
  signal,
} = {}) {
  const params = {
    q: texto === undefined || texto === null ? undefined : texto.trim(),
    uf,
    tipo,
    apenas_telemetricas: apenasTelemetricas,
  };

  return usaApiReal
    ? getJson("/estacoes", { params, signal })
    : mockListStations({
        texto,
        uf,
        tipo,
        apenasTelemetricas,
        signal,
      });
}

/** GET /estacoes/proximas */
export function listarEstacoesProximas({ lat, lon, raioKm = 50, signal } = {}) {
  const params = { lat, lon, raio_km: raioKm };

  return usaApiReal
    ? getJson("/estacoes/proximas", { params, signal })
    : mockListNearbyStations({ lat, lon, raioKm, signal });
}

/** GET /estacoes/{codigo} */
export function obterEstacao(codigo, { signal } = {}) {
  const path = `/estacoes/${encodeURIComponent(codigo)}`;
  return usaApiReal
    ? getJson(path, { signal })
    : mockGetStation(codigo, { signal });
}

/** GET /estacoes/{codigo}/limites */
export function obterLimitesEstacao(codigo, { signal } = {}) {
  const path = `/estacoes/${encodeURIComponent(codigo)}/limites`;
  return usaApiReal
    ? getJson(path, { signal })
    : mockGetStationLimits(codigo, { signal });
}

/** GET /estacoes/{codigo}/chuva-mensal */
export function obterChuvaMensal(codigo, { signal } = {}) {
  const path = `/estacoes/${encodeURIComponent(codigo)}/chuva-mensal`;
  return usaApiReal
    ? getJson(path, { signal })
    : mockGetMonthlyRain(codigo, { signal });
}

/** GET /estacoes/{codigo}/medicoes */
export function listarMedicoesEstacao(
  codigo,
  { grandeza, inicio, fim, signal } = {},
) {
  const path = `/estacoes/${encodeURIComponent(codigo)}/medicoes`;
  const params = { grandeza, inicio, fim };

  return usaApiReal
    ? getJson(path, { params, signal })
    : mockListStationMeasurements(codigo, {
        grandeza,
        inicio,
        fim,
        signal,
      });
}

/** GET /municipios/{uf}/{nome}/situacao */
export function obterSituacaoMunicipio(uf, nome, { signal } = {}) {
  const path = `/municipios/${encodeURIComponent(uf)}/${encodeURIComponent(
    nome,
  )}/situacao`;

  return usaApiReal
    ? getJson(path, { signal })
    : mockGetMunicipalitySituation(uf, nome, { signal });
}

/** GET /alertas */
export function listarAlertasAtivos({ uf, signal } = {}) {
  return usaApiReal
    ? getJson("/alertas", { params: { uf }, signal })
    : mockListActiveAlerts({ uf, signal });
}

/** GET /estacoes/{codigo}/alertas?limite= */
export function listarHistoricoAlertasEstacao(
  codigo,
  { limite = 50, signal } = {},
) {
  const path = `/estacoes/${encodeURIComponent(codigo)}/alertas`;
  return usaApiReal
    ? getJson(path, { params: { limite }, signal })
    : mockListStationAlertHistory(codigo, { limite, signal });
}

/** POST /auth/cadastro */
export function cadastrarConta({ nome, email, senha }) {
  return usaApiReal
    ? sendJson("/auth/cadastro", {
        method: "POST",
        body: { nome, email, senha },
      })
    : mockCadastrar({ nome, email, senha });
}

/** POST /auth/login */
export function entrarConta({ email, senha }) {
  return usaApiReal
    ? sendJson("/auth/login", {
        method: "POST",
        body: { email, senha },
      })
    : mockEntrar({ email, senha });
}

/** GET /auth/me */
export function obterConta(token) {
  return usaApiReal ? sendJson("/auth/me", { token }) : mockObterConta(token);
}

/** POST /auth/logout */
export function encerrarSessaoConta(token) {
  return usaApiReal
    ? sendJson("/auth/logout", { method: "POST", token })
    : mockEncerrarSessao(token);
}

/** GET /me/notificacoes */
export function listarPreferenciasNotificacao(token) {
  return usaApiReal
    ? sendJson("/me/notificacoes", { token })
    : mockListNotificationPreferences();
}

/** PUT /me/notificacoes/{canal} */
export function salvarPreferenciaNotificacao(token, canal, preferencia) {
  const caminho = `/me/notificacoes/${encodeURIComponent(canal)}`;
  return usaApiReal
    ? sendJson(caminho, { method: "PUT", body: preferencia, token })
    : mockSaveNotificationPreference(canal, preferencia);
}

/** GET /me/locais */
export function listarLocaisConta(token) {
  return usaApiReal
    ? sendJson("/me/locais", { token })
    : mockListarLocais(token);
}

/** POST /me/locais — `{ rotulo, latitude, longitude, raio_km }` */
export function criarLocalConta(token, local) {
  return usaApiReal
    ? sendJson("/me/locais", { method: "POST", body: local, token })
    : mockCriarLocal(token, local);
}

/** PATCH /me/locais/{id} — só os campos enviados mudam. */
export function atualizarLocalConta(token, id, alteracoes) {
  const caminho = `/me/locais/${encodeURIComponent(id)}`;
  return usaApiReal
    ? sendJson(caminho, { method: "PATCH", body: alteracoes, token })
    : mockAtualizarLocal(token, id, alteracoes);
}

/** DELETE /me/locais/{id} */
export function removerLocalConta(token, id) {
  const caminho = `/me/locais/${encodeURIComponent(id)}`;
  return usaApiReal
    ? sendJson(caminho, { method: "DELETE", token })
    : mockRemoverLocal(token, id);
}
