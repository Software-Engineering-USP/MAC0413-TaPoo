import { ApiError } from "./erros";
import alertasSimulados from "../mocks/alertas.json";
import estacoesSimuladas from "../mocks/estacoes.json";
import exemploCadastro from "../mocks/auth-cadastro.json";
import exemploLogin from "../mocks/auth-login.json";
import exemploConta from "../mocks/auth-me.json";
import erroNaoAutenticado from "../mocks/erro-401.json";
import erroEmailDuplicado from "../mocks/erro-409.json";

// Gerados a partir da fonte simulada do backend (`uv run python -m scripts.gerar_contrato`).
const mockStations = estacoesSimuladas;
const mockAlerts = alertasSimulados;

const severityRank = {
  NORMAL: 0,
  ATENCAO: 1,
  ALERTA: 2,
  EMERGENCIA: 3,
};

const units = {
  CHUVA: { label: "Chuva", unit: "mm" },
  NIVEL: { label: "Nível", unit: "cm" },
  VAZAO: { label: "Vazão", unit: "m3/s" },
};

function normalizedText(value) {
  return String(value ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLocaleLowerCase("pt-BR");
}

function throwIfAborted(signal) {
  if (signal?.aborted)
    throw new DOMException("Requisição cancelada.", "AbortError");
}

function mockResult(signal, callback) {
  return Promise.resolve().then(() => {
    throwIfAborted(signal);
    return callback();
  });
}

function notFound(message) {
  return new ApiError(message, 404);
}

function validationError(message) {
  return new ApiError(message, 422);
}

// Como a API: estação cujo provedor não está integrado responde 409 nas leituras.
function throwIfReadingsNotIntegrated(station) {
  if (station.leituras_integradas === false) {
    throw new ApiError(
      `As leituras da estação ${station.codigo} vêm do ${station.provedor_leituras}, que ainda não está integrado.`,
      409,
    );
  }
}

export function mockHealth({ signal } = {}) {
  return mockResult(signal, () => ({ status: "ok" }));
}

export function mockGetMetadata({ signal } = {}) {
  return mockResult(signal, () => ({ origem_dados: "simulado" }));
}

export function mockListStations({
  texto,
  uf,
  tipo,
  apenasTelemetricas = false,
  signal,
} = {}) {
  return mockResult(signal, () => {
    const trimmedQuery = texto == null ? undefined : texto.trim();
    if (
      (trimmedQuery !== undefined && trimmedQuery.length < 2) ||
      trimmedQuery?.length > 100
    ) {
      throw validationError("A busca deve ter entre 2 e 100 caracteres.");
    }
    if (uf && uf.length !== 2) {
      throw validationError("Informe uma sigla de estado com 2 caracteres.");
    }
    if (tipo && !["FLUVIOMETRICA", "PLUVIOMETRICA"].includes(tipo)) {
      throw validationError("Tipo de estação inválido.");
    }

    const queryWords = normalizedText(trimmedQuery).split(" ").filter(Boolean);

    return mockStations.filter((station) => {
      if (uf && station.uf !== uf.toUpperCase()) return false;
      if (tipo && station.tipo !== tipo) return false;
      if (apenasTelemetricas && !station.telemetrica) return false;
      if (queryWords.length === 0) return true;

      const searchableText = normalizedText(
        [station.nome, station.municipio, station.rio]
          .filter(Boolean)
          .join(" "),
      );
      return queryWords.every((word) => searchableText.includes(word));
    });
  });
}

function distanceInKm(latitudeA, longitudeA, latitudeB, longitudeB) {
  const radians = (degrees) => (degrees * Math.PI) / 180;
  const latitudeDelta = radians(latitudeB - latitudeA);
  const longitudeDelta = radians(longitudeB - longitudeA);
  const haversine =
    Math.sin(latitudeDelta / 2) ** 2 +
    Math.cos(radians(latitudeA)) *
      Math.cos(radians(latitudeB)) *
      Math.sin(longitudeDelta / 2) ** 2;

  return 6371 * 2 * Math.atan2(Math.sqrt(haversine), Math.sqrt(1 - haversine));
}

export function mockListNearbyStations({ lat, lon, raioKm = 50, signal } = {}) {
  return mockResult(signal, () => {
    if (
      !Number.isFinite(Number(lat)) ||
      !Number.isFinite(Number(lon)) ||
      Number(lat) < -90 ||
      Number(lat) > 90 ||
      Number(lon) < -180 ||
      Number(lon) > 180 ||
      !Number.isFinite(Number(raioKm)) ||
      Number(raioKm) <= 0 ||
      Number(raioKm) > 1000
    ) {
      throw validationError("Coordenadas ou raio inválidos.");
    }

    return mockStations
      .map((station) => ({
        ...station,
        distancia_km: distanceInKm(
          Number(lat),
          Number(lon),
          station.latitude,
          station.longitude,
        ),
      }))
      .filter((station) => station.distancia_km <= Number(raioKm))
      .sort((first, second) => first.distancia_km - second.distancia_km);
  });
}

export function mockGetStation(codigo, { signal } = {}) {
  return mockResult(signal, () => {
    const station = mockStations.find((item) => item.codigo === Number(codigo));
    if (!station) throw notFound(`Estação ${codigo} não encontrada.`);
    return station;
  });
}

export function mockGetMonthlyRain(codigo, { signal } = {}) {
  return mockResult(signal, () => {
    const station = mockStations.find((item) => item.codigo === Number(codigo));
    if (!station) throw notFound(`Estação ${codigo} não encontrada.`);
    throwIfReadingsNotIntegrated(station);
    if (!station.grandezas.includes("CHUVA")) {
      throw validationError(`A estação ${codigo} não mede chuva.`);
    }
    const agora = new Date();
    return {
      codigo_estacao: station.codigo,
      ano: agora.getFullYear(),
      mes: agora.getMonth() + 1,
      acumulado_mm: 182.4,
      medicoes: 640,
      normal_mm: 141.2,
      percentual: 129.2,
      classificacao: "ACIMA",
      classificacao_rotulo: "Acima do normal",
      atualizado: true,
      referencia: {
        codigo: "83781",
        nome: "SÃO PAULO (MIRANTE)",
        uf: "SP",
        latitude: -23.5,
        longitude: -46.62,
        distancia_km: 3.2,
      },
    };
  });
}

export function mockGetStationLimits(codigo, { signal } = {}) {
  return mockResult(signal, () => {
    const station = mockStations.find((item) => item.codigo === Number(codigo));
    if (!station) throw notFound(`Estação ${codigo} não encontrada.`);
    const limitsByStation = {
      90000001: [
        {
          grandeza: "NIVEL",
          tipo: "COTA",
          descricao: "Cotas ilustrativas de referência",
          unidade: "cm",
          janela_horas: null,
          atencao: 300,
          alerta: 400,
          emergencia: 500,
        },
      ],
      90000002: [
        {
          grandeza: "CHUVA",
          tipo: "CHUVA_ACUMULADA",
          descricao: "Limites de chuva de demonstração",
          unidade: "mm",
          janela_horas: 24,
          atencao: 30,
          alerta: 50,
          emergencia: 80,
        },
      ],
      90000003: [
        {
          grandeza: "NIVEL",
          tipo: "COTA",
          descricao: "Cotas ilustrativas de referência",
          unidade: "cm",
          janela_horas: null,
          atencao: 250,
          alerta: 320,
          emergencia: 400,
        },
      ],
      90000004: [
        {
          grandeza: "CHUVA",
          tipo: "CHUVA_ACUMULADA",
          descricao: "Limites de chuva acumulada",
          unidade: "mm",
          janela_horas: 24,
          atencao: 30,
          alerta: 50,
          emergencia: 80,
        },
        {
          grandeza: "CHUVA",
          tipo: "CHUVA_PREVISTA",
          descricao: "Limites de chuva prevista",
          unidade: "mm",
          janela_horas: 24,
          atencao: 30,
          alerta: 50,
          emergencia: 80,
        },
      ],
    };
    if (limitsByStation[station.codigo]) return limitsByStation[station.codigo];
    // Estações extras da fonte simulada usam as mesmas regras padrão do backend.
    return station.tipo === "FLUVIOMETRICA"
      ? [{ ...limitsByStation[90000001][0], descricao: "Cotas de exemplo" }]
      : [{ ...limitsByStation[90000002][0], descricao: "Limites de exemplo" }];
  });
}

export function mockListStationMeasurements(
  codigo,
  { grandeza, inicio, fim, signal } = {},
) {
  return mockResult(signal, () => {
    const station = mockStations.find((item) => item.codigo === Number(codigo));
    if (!station) throw notFound(`Estação ${codigo} não encontrada.`);
    throwIfReadingsNotIntegrated(station);
    const unit = units[grandeza];
    if (!unit || !station.grandezas.includes(grandeza)) {
      throw validationError(
        "Grandeza inválida ou não disponível para a estação.",
      );
    }

    const end = fim ? new Date(fim) : new Date();
    const start = inicio
      ? new Date(inicio)
      : new Date(end.getTime() - 24 * 60 * 60 * 1000);
    const duration = end.getTime() - start.getTime();
    const maxDuration = 31 * 24 * 60 * 60 * 1000;
    if (
      Number.isNaN(start.getTime()) ||
      Number.isNaN(end.getTime()) ||
      duration < 0 ||
      duration > maxDuration
    ) {
      throw validationError("Período inválido para consultar medições.");
    }

    const hour = 60 * 60 * 1000;
    const measurements = [];
    const valueByGrandeza = {
      CHUVA: (index) => (index % 4) * 0.5,
      NIVEL: (index) => 430 + (index % 7) * 2,
      VAZAO: (index) => 18 + (index % 5) * 1.5,
    };
    for (
      let timestamp = start.getTime();
      timestamp <= end.getTime();
      timestamp += hour
    ) {
      const index = measurements.length;
      const value = valueByGrandeza[grandeza](index);

      measurements.push({
        data_hora_utc: new Date(timestamp).toISOString(),
        valor: value,
        consistencia: index % 2 === 0 ? "CONSISTIDO" : "BRUTO",
        status_fonte: "DADO_FICTICIO",
        origem: "TELEMETRICA",
        atualizado_na_fonte_em: new Date(timestamp).toISOString(),
      });
    }

    return {
      codigo_estacao: station.codigo,
      grandeza,
      grandeza_rotulo: unit.label,
      unidade: unit.unit,
      inicio: start.toISOString(),
      fim: end.toISOString(),
      medicoes: measurements,
    };
  });
}

export function mockGetMunicipalitySituation(uf, nome, { signal } = {}) {
  return mockResult(signal, () => {
    const stations = mockStations
      .filter(
        (station) =>
          station.uf === uf.toUpperCase() &&
          normalizedText(station.municipio) === normalizedText(nome),
      )
      .sort(
        (first, second) =>
          severityRank[second.severidade] - severityRank[first.severidade] ||
          first.codigo - second.codigo,
      );
    if (stations.length === 0) {
      throw notFound(`Município ${nome}, ${uf.toUpperCase()} não encontrado.`);
    }

    const worstStation = stations.reduce(
      (worst, station) =>
        severityRank[station.severidade] > severityRank[worst.severidade]
          ? station
          : worst,
      stations[0],
    );

    return {
      uf: uf.toUpperCase(),
      municipio: stations[0].municipio,
      severidade: worstStation.severidade,
      severidade_rotulo: worstStation.severidade_rotulo,
      estacoes: stations,
    };
  });
}

export function mockListActiveAlerts({ uf, signal } = {}) {
  return mockResult(signal, () => {
    if (!uf) return mockAlerts;
    const daUf = new Set(
      mockStations
        .filter((station) => station.uf === uf.toUpperCase())
        .map((station) => station.codigo),
    );
    return mockAlerts.filter((alert) => daUf.has(alert.codigo_estacao));
  });
}

export function mockListStationAlertHistory(
  codigo,
  { limite = 50, signal } = {},
) {
  return mockResult(signal, () => {
    const station = mockStations.find((item) => item.codigo === Number(codigo));
    if (!station)
      throw notFound(`Esta\u00e7\u00e3o ${codigo} n\u00e3o encontrada.`);
    if (
      !Number.isInteger(Number(limite)) ||
      Number(limite) < 1 ||
      Number(limite) > 500
    ) {
      throw validationError("O limite deve estar entre 1 e 500.");
    }
    return mockAlerts
      .filter((alert) => alert.codigo_estacao === station.codigo)
      .slice(0, Number(limite));
  });
}

const CHAVE_CONTA_MOCK = "aquaWatchMockAccount";
const CHAVE_TOKEN_MOCK = "aquaWatchMockToken";

function lerContaMock() {
  try {
    const conta = localStorage.getItem(CHAVE_CONTA_MOCK);
    return conta ? JSON.parse(conta) : null;
  } catch {
    return null;
  }
}

function salvarContaMock(conta) {
  try {
    localStorage.setItem(CHAVE_CONTA_MOCK, JSON.stringify(conta));
  } catch {
    throw new ApiError(
      "Não foi possível salvar a conta simulada neste navegador.",
      500,
    );
  }
}

function criarSessaoMock(exemplo, usuario) {
  const identificador = globalThis.crypto?.randomUUID?.() ?? Date.now();
  const token = `demo-${identificador}`;
  const expiraEm = new Date(Date.now() + 30 * 24 * 60 * 60 * 1000);
  try {
    localStorage.setItem(CHAVE_TOKEN_MOCK, token);
  } catch {
    throw new ApiError(
      "Não foi possível manter a sessão simulada neste navegador.",
      500,
    );
  }
  return {
    ...exemplo,
    token,
    tipo: "Bearer",
    expira_em: expiraEm.toISOString(),
    usuario,
  };
}

/** Cadastro simulado; a conta fica neste navegador e não envia dados ao servidor. */
export function mockCadastrar({ nome, email, senha }) {
  return mockResult(undefined, () => {
    const nomeNormalizado = nome?.trim();
    const emailNormalizado = email?.trim();
    if (!nomeNormalizado || !emailNormalizado || !senha) {
      throw validationError("Informe nome, e-mail e senha para criar a conta.");
    }

    const contaAtual = lerContaMock();
    if (
      contaAtual?.email?.toLocaleLowerCase("pt-BR") ===
      emailNormalizado.toLocaleLowerCase("pt-BR")
    ) {
      const detalhe = erroEmailDuplicado.detail.replace(
        "ana@exemplo.com",
        emailNormalizado,
      );
      throw new ApiError(detalhe, 409);
    }

    const usuario = {
      id: globalThis.crypto?.randomUUID?.() ?? `demo-${Date.now()}`,
      nome: nomeNormalizado,
      email: emailNormalizado,
      status: "ATIVO",
      criado_em: new Date().toISOString(),
    };
    salvarContaMock(usuario);
    return criarSessaoMock(exemploCadastro, usuario);
  });
}

/** Login simulado; no modo de demonstração a senha não é validada pelo backend. */
export function mockEntrar({ email, senha }) {
  return mockResult(undefined, () => {
    const conta = lerContaMock();
    const emailNormalizado = email?.trim();
    if (
      !conta ||
      !emailNormalizado ||
      !senha ||
      conta.email.toLocaleLowerCase("pt-BR") !==
        emailNormalizado.toLocaleLowerCase("pt-BR")
    ) {
      throw new ApiError("E-mail ou senha inválidos.", 401);
    }
    return criarSessaoMock(exemploLogin, conta);
  });
}

/** Restaura o perfil da sessão simulada no armazenamento local. */
export function mockObterConta(token) {
  return mockResult(undefined, () => {
    let tokenAtual;
    try {
      tokenAtual = localStorage.getItem(CHAVE_TOKEN_MOCK);
    } catch {
      tokenAtual = null;
    }
    const conta = lerContaMock();
    if (!token || token !== tokenAtual || !conta) {
      throw new ApiError(erroNaoAutenticado.detail, 401);
    }
    return { ...exemploConta, ...conta };
  });
}

/** Encerra a sessão simulada e mantém a conta disponível para um novo login. */
export function mockEncerrarSessao(token) {
  return mockResult(undefined, () => {
    let tokenAtual;
    try {
      tokenAtual = localStorage.getItem(CHAVE_TOKEN_MOCK);
    } catch {
      tokenAtual = null;
    }
    if (!token || token !== tokenAtual) {
      throw new ApiError(erroNaoAutenticado.detail, 401);
    }
    localStorage.removeItem(CHAVE_TOKEN_MOCK);
    return null;
  });
}

const NOTIFICATION_PREFERENCES_KEY = "aquaWatchNotificationPreferences";
const DEFAULT_EMAIL_PREFERENCE = {
  canal: "EMAIL",
  ativa: false,
  severidade_minima: "ALERTA",
  severidade_minima_rotulo: "Alerta",
};
const NOTIFICATION_SEVERITIES = {
  ATENCAO: "Atenção",
  ALERTA: "Alerta",
  EMERGENCIA: "Emergência",
};

function readNotificationPreference() {
  try {
    const saved = localStorage.getItem(NOTIFICATION_PREFERENCES_KEY);
    if (saved) {
      const preference = JSON.parse(saved);
      if (preference?.canal === "EMAIL") return preference;
    }
  } catch {
    // Mantém a preferência padrão se o armazenamento local estiver indisponível.
  }
  return DEFAULT_EMAIL_PREFERENCE;
}

/** GET /me/notificacoes — preferência local para desenvolvimento sem API. */
export function mockListNotificationPreferences({ signal } = {}) {
  return mockResult(signal, () => [readNotificationPreference()]);
}

/** PUT /me/notificacoes/{canal} — persiste a preferência simulada no navegador. */
export function mockSaveNotificationPreference(
  canal,
  { ativa, severidade_minima },
  { signal } = {},
) {
  return mockResult(signal, () => {
    const rotulo = NOTIFICATION_SEVERITIES[severidade_minima];
    if (canal !== "EMAIL" || !rotulo || typeof ativa !== "boolean") {
      throw validationError("Preferência de notificação inválida.");
    }

    const preference = {
      canal,
      ativa,
      severidade_minima,
      severidade_minima_rotulo: rotulo,
    };
    try {
      localStorage.setItem(
        NOTIFICATION_PREFERENCES_KEY,
        JSON.stringify(preference),
      );
    } catch {
      throw new ApiError(
        "Não foi possível salvar a preferência neste navegador.",
        500,
      );
    }
    return preference;
  });
}

// Locais da conta simulada: ficam neste navegador, como a própria conta simulada.
const CHAVE_LOCAIS_MOCK = "aquaWatchMockLocais";
const LIMITE_LOCAIS_MOCK = 20;
const RAIO_MAXIMO_MOCK_KM = 50;

function exigirSessaoMock(token) {
  let tokenAtual;
  try {
    tokenAtual = localStorage.getItem(CHAVE_TOKEN_MOCK);
  } catch {
    tokenAtual = null;
  }
  if (!token || token !== tokenAtual) {
    throw new ApiError(erroNaoAutenticado.detail, 401);
  }
}

function lerLocaisMock() {
  try {
    const locais = JSON.parse(localStorage.getItem(CHAVE_LOCAIS_MOCK));
    return Array.isArray(locais) ? locais : [];
  } catch {
    return [];
  }
}

function salvarLocaisMock(locais) {
  try {
    localStorage.setItem(CHAVE_LOCAIS_MOCK, JSON.stringify(locais));
  } catch {
    throw new ApiError(
      "Não foi possível salvar o local simulado neste navegador.",
      500,
    );
  }
}

function validarLocalMock({ rotulo, latitude, longitude, raio_km }) {
  if (rotulo !== undefined && !String(rotulo).trim()) {
    throw validationError("O nome do local não pode ficar vazio.");
  }
  if (
    (latitude !== undefined && !Number.isFinite(latitude)) ||
    (longitude !== undefined && !Number.isFinite(longitude))
  ) {
    throw validationError("Coordenadas inválidas.");
  }
  if (
    raio_km !== undefined &&
    !(raio_km > 0 && raio_km <= RAIO_MAXIMO_MOCK_KM)
  ) {
    throw validationError(
      `raio do local precisa estar entre 0 e ${RAIO_MAXIMO_MOCK_KM} km`,
    );
  }
}

function buscarLocalMock(locais, id) {
  const local = locais.find((item) => item.id === id);
  if (!local) throw notFound("local salvo não encontrado");
  return local;
}

/** GET /me/locais simulado. */
export function mockListarLocais(token) {
  return mockResult(undefined, () => {
    exigirSessaoMock(token);
    return lerLocaisMock();
  });
}

/** POST /me/locais simulado, com o mesmo limite por conta da API. */
export function mockCriarLocal(token, local) {
  return mockResult(undefined, () => {
    exigirSessaoMock(token);
    validarLocalMock(local);
    const locais = lerLocaisMock();
    if (locais.length >= LIMITE_LOCAIS_MOCK) {
      throw validationError(
        `cada conta pode ter no máximo ${LIMITE_LOCAIS_MOCK} locais salvos`,
      );
    }
    const novo = {
      id: globalThis.crypto?.randomUUID?.() ?? `local-${Date.now()}`,
      rotulo: String(local.rotulo).trim(),
      latitude: local.latitude,
      longitude: local.longitude,
      nome_local: local.nome_local ?? null,
      raio_km: local.raio_km ?? 10,
      criado_em: new Date().toISOString(),
    };
    salvarLocaisMock([...locais, novo]);
    return novo;
  });
}

/** PATCH /me/locais/{id} simulado. */
export function mockAtualizarLocal(token, id, alteracoes) {
  return mockResult(undefined, () => {
    exigirSessaoMock(token);
    validarLocalMock(alteracoes);
    const locais = lerLocaisMock();
    const atualizado = { ...buscarLocalMock(locais, id) };
    if (alteracoes.rotulo !== undefined) {
      atualizado.rotulo = String(alteracoes.rotulo).trim();
    }
    if (alteracoes.raio_km !== undefined)
      atualizado.raio_km = alteracoes.raio_km;
    salvarLocaisMock(
      locais.map((item) => (item.id === id ? atualizado : item)),
    );
    return atualizado;
  });
}

/** DELETE /me/locais/{id} simulado. */
export function mockRemoverLocal(token, id) {
  return mockResult(undefined, () => {
    exigirSessaoMock(token);
    const locais = lerLocaisMock();
    buscarLocalMock(locais, id);
    salvarLocaisMock(locais.filter((item) => item.id !== id));
    return null;
  });
}
