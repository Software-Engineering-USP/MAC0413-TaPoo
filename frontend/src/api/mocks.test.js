import { beforeEach, describe, expect, it, vi } from "vitest";
import alertasSimulados from "../mocks/alertas.json";
import estacoesSimuladas from "../mocks/estacoes.json";
import {
  mockGetMetadata,
  mockGetMonthlyRain,
  mockGetMunicipalitySituation,
  mockGetStation,
  mockGetStationLimits,
  mockHealth,
  mockCadastrar,
  mockAtualizarLocal,
  mockCriarLocal,
  mockListarLocais,
  mockRemoverLocal,
  mockEncerrarSessao,
  mockEntrar,
  mockListActiveAlerts,
  mockListNearbyStations,
  mockListNotificationPreferences,
  mockListStationAlertHistory,
  mockListStationMeasurements,
  mockListStations,
  mockObterConta,
  mockSaveNotificationPreference,
} from "./mocks";
import { ApiError } from "./erros";

describe("API simulada", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("retorna saúde e origem simulada e respeita cancelamento", async () => {
    await expect(mockHealth()).resolves.toEqual({ status: "ok" });
    await expect(mockGetMetadata()).resolves.toEqual({
      origem_dados: "simulado",
    });

    const controller = new AbortController();
    controller.abort();
    await expect(
      mockHealth({ signal: controller.signal }),
    ).rejects.toMatchObject({ name: "AbortError" });
  });

  it("filtra as estações por texto normalizado, UF, tipo e telemetria", async () => {
    const result = await mockListStations({
      texto: "tiete sao paulo",
      uf: "sp",
      tipo: "FLUVIOMETRICA",
      apenasTelemetricas: true,
    });
    expect(result.map((station) => station.codigo)).toEqual([90000001]);
    const rjCount = estacoesSimuladas.filter((s) => s.uf === "RJ").length;
    const telemetricCount = estacoesSimuladas.filter(
      (s) => s.telemetrica,
    ).length;
    await expect(mockListStations({ uf: "RJ" })).resolves.toHaveLength(rjCount);
    await expect(
      mockListStations({ apenasTelemetricas: true }),
    ).resolves.toHaveLength(telemetricCount);
  });

  it.each([
    [{ texto: "x" }, 422],
    [{ uf: "São" }, 422],
    [{ tipo: "INVALIDA" }, 422],
  ])("rejeita filtros inválidos %#", async (filters, status) => {
    await expect(mockListStations(filters)).rejects.toMatchObject({ status });
  });

  it("ordena estações próximas por distância e valida coordenadas e raio", async () => {
    const stations = await mockListNearbyStations({
      lat: -23.52,
      lon: -46.63,
      raioKm: 50,
    });
    expect(stations[0].codigo).toBe(90000001);
    expect(stations[0].distancia_km).toBe(0);
    await expect(
      mockListNearbyStations({ lat: 91, lon: -46, raioKm: 5 }),
    ).rejects.toMatchObject({ status: 422 });
    await expect(
      mockListNearbyStations({ lat: -23, lon: -46, raioKm: 0 }),
    ).rejects.toMatchObject({ status: 422 });
  });

  it("busca uma estação ou informa 404", async () => {
    await expect(mockGetStation("90000001")).resolves.toMatchObject({
      codigo: 90000001,
    });
    await expect(mockGetStation(12)).rejects.toMatchObject({ status: 404 });
  });

  it("retorna chuva mensal e limites das estações", async () => {
    const rain = await mockGetMonthlyRain(90000001);
    expect(rain).toMatchObject({ classificacao: "ACIMA" });
    expect(await mockGetStationLimits(90000001)).toHaveLength(1);
    expect(await mockGetStationLimits(90000004)).toHaveLength(2);
    expect(await mockGetStationLimits(90000005)).toHaveLength(1);
    await expect(mockGetMonthlyRain(90000002)).resolves.toMatchObject({
      classificacao: "ACIMA",
    });
    await expect(mockGetStationLimits(80)).rejects.toMatchObject({
      status: 404,
    });
    await expect(mockGetMonthlyRain(80)).rejects.toMatchObject({ status: 404 });
  });

  it("gera medições no intervalo e rejeita grandezas e períodos inválidos", async () => {
    const start = "2026-01-01T00:00:00.000Z";
    const end = "2026-01-01T02:00:00.000Z";
    const series = await mockListStationMeasurements(90000001, {
      grandeza: "NIVEL",
      inicio: start,
      fim: end,
    });
    expect(series.medicoes).toHaveLength(3);
    expect(series.unidade).toBe("cm");
    expect(series.medicoes[0].valor).toBe(430);
    await expect(
      mockListStationMeasurements(90000002, { grandeza: "NIVEL" }),
    ).rejects.toMatchObject({ status: 422 });
    await expect(
      mockListStationMeasurements(90000001, {
        grandeza: "CHUVA",
        inicio: "inválida",
        fim: end,
      }),
    ).rejects.toMatchObject({ status: 422 });
    await expect(
      mockListStationMeasurements(90000001, {
        grandeza: "CHUVA",
        inicio: end,
        fim: start,
      }),
    ).rejects.toMatchObject({ status: 422 });
    await expect(
      mockListStationMeasurements(90000001, {
        grandeza: "CHUVA",
        inicio: start,
        fim: "2026-02-05T00:00:00.000Z",
      }),
    ).rejects.toMatchObject({ status: 422 });
    await expect(
      mockListStationMeasurements(80, { grandeza: "NIVEL" }),
    ).rejects.toMatchObject({ status: 404 });
  });

  it("avalia a situação municipal ignorando acentos e ordenando gravidade", async () => {
    const situation = await mockGetMunicipalitySituation("sp", "sao paulo");
    expect(situation.municipio).toBe("São Paulo");
    expect(situation.estacoes.map((station) => station.severidade)).toEqual([
      "ALERTA",
      "ATENCAO",
      "NORMAL",
    ]);
    // A estação do Cemaden entra no município, mas sem leituras integradas.
    expect(situation.estacoes.at(-1)).toMatchObject({
      provedor_leituras: "CEMADEN",
      leituras_integradas: false,
    });
    await expect(
      mockGetMunicipalitySituation("ZZ", "Cidade inexistente"),
    ).rejects.toMatchObject({ status: 404 });
  });

  it("responde 409 nas leituras de estação sem provedor integrado", async () => {
    const semLeituras = estacoesSimuladas.find(
      (station) => station.leituras_integradas === false,
    );
    expect(semLeituras).toMatchObject({ provedor_leituras: "CEMADEN" });
    await expect(
      mockListStationMeasurements(semLeituras.codigo, { grandeza: "CHUVA" }),
    ).rejects.toMatchObject({ status: 409 });
    await expect(mockGetMonthlyRain(semLeituras.codigo)).rejects.toMatchObject({
      status: 409,
    });
  });

  it("retorna alertas ativos e valida histórico e limite", async () => {
    await expect(mockListActiveAlerts()).resolves.toHaveLength(
      alertasSimulados.length,
    );
    const ufPorCodigo = new Map(
      estacoesSimuladas.map((station) => [station.codigo, station.uf]),
    );
    const doRio = await mockListActiveAlerts({ uf: "rj" });
    expect(doRio.length).toBeGreaterThan(0);
    expect(doRio.length).toBeLessThan(alertasSimulados.length);
    expect(
      doRio.every((alert) => ufPorCodigo.get(alert.codigo_estacao) === "RJ"),
    ).toBe(true);
    await expect(mockListActiveAlerts({ uf: "TO" })).resolves.toEqual([]);
    await expect(mockListStationAlertHistory(90000001)).resolves.toHaveLength(
      1,
    );
    await expect(
      mockListStationAlertHistory(90000001, { limite: 501 }),
    ).rejects.toBeInstanceOf(ApiError);
    await expect(mockListStationAlertHistory(999)).rejects.toMatchObject({
      status: 404,
    });
  });

  it("cadastra, autentica, restaura e encerra uma sessão local simulada", async () => {
    const cadastro = await mockCadastrar({
      nome: " Ana Silva ",
      email: "ana@example.com ",
      senha: "senha-ficticia",
    });
    expect(cadastro.usuario).toMatchObject({
      nome: "Ana Silva",
      email: "ana@example.com",
      status: "ATIVO",
    });
    expect(localStorage.getItem("aquaWatchMockAccount")).toContain(
      "ana@example.com",
    );
    expect(localStorage.getItem("aquaWatchMockToken")).toBe(cadastro.token);

    await expect(mockObterConta(cadastro.token)).resolves.toMatchObject({
      nome: "Ana Silva",
      email: "ana@example.com",
    });
    const login = await mockEntrar({
      email: "ANA@EXAMPLE.COM",
      senha: "qualquer-senha-de-demo",
    });
    expect(login.usuario.email).toBe("ana@example.com");

    await expect(mockEncerrarSessao(login.token)).resolves.toBeNull();
    expect(localStorage.getItem("aquaWatchMockToken")).toBeNull();
    await expect(mockObterConta(login.token)).rejects.toMatchObject({
      status: 401,
    });
  });

  it("rejeita cadastro repetido, campos incompletos e credenciais inválidas", async () => {
    await expect(
      mockCadastrar({ nome: " ", email: "", senha: "" }),
    ).rejects.toMatchObject({ status: 422 });
    await mockCadastrar({
      nome: "Ana",
      email: "ana@example.com",
      senha: "senha",
    });
    await expect(
      mockCadastrar({
        nome: "Ana",
        email: "ANA@example.com",
        senha: "outra-senha",
      }),
    ).rejects.toMatchObject({ status: 409 });
    await expect(
      mockEntrar({ email: "outra@example.com", senha: "senha" }),
    ).rejects.toMatchObject({ status: 401 });
    await expect(mockEntrar({ email: "", senha: "" })).rejects.toMatchObject({
      status: 401,
    });
    await expect(mockObterConta("token-incorreto")).rejects.toMatchObject({
      status: 401,
    });
    await expect(mockEncerrarSessao("token-incorreto")).rejects.toMatchObject({
      status: 401,
    });
  });

  it("trata armazenamento indisponível e conta simulada corrompida", async () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("storage bloqueado");
    });
    await expect(
      mockCadastrar({ nome: "Ana", email: "ana@example.com", senha: "senha" }),
    ).rejects.toMatchObject({ status: 500 });

    vi.restoreAllMocks();
    localStorage.setItem("aquaWatchMockAccount", "{");
    localStorage.setItem("aquaWatchMockToken", "token-salvo");
    await expect(mockObterConta("token-salvo")).rejects.toMatchObject({
      status: 401,
    });

    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("storage bloqueado");
    });
    await expect(mockObterConta("token-salvo")).rejects.toMatchObject({
      status: 401,
    });
    await expect(mockEncerrarSessao("token-salvo")).rejects.toMatchObject({
      status: 401,
    });
  });
});

describe("preferências de notificação simuladas", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });

  it("começa desligada e persiste o que for salvo no navegador", async () => {
    await expect(mockListNotificationPreferences()).resolves.toEqual([
      expect.objectContaining({ canal: "EMAIL", ativa: false }),
    ]);
    await expect(
      mockSaveNotificationPreference("EMAIL", {
        ativa: true,
        severidade_minima: "ATENCAO",
      }),
    ).resolves.toEqual({
      canal: "EMAIL",
      ativa: true,
      severidade_minima: "ATENCAO",
      severidade_minima_rotulo: "Atenção",
    });
    await expect(mockListNotificationPreferences()).resolves.toEqual([
      expect.objectContaining({ ativa: true, severidade_minima: "ATENCAO" }),
    ]);
  });

  it("ignora armazenamento corrompido ou de outro canal", async () => {
    localStorage.setItem("aquaWatchNotificationPreferences", "{");
    await expect(mockListNotificationPreferences()).resolves.toEqual([
      expect.objectContaining({ ativa: false }),
    ]);
    localStorage.setItem(
      "aquaWatchNotificationPreferences",
      JSON.stringify({ canal: "SMS", ativa: true }),
    );
    await expect(mockListNotificationPreferences()).resolves.toEqual([
      expect.objectContaining({ canal: "EMAIL", ativa: false }),
    ]);
  });

  it.each([
    ["SMS", { ativa: true, severidade_minima: "ALERTA" }],
    ["EMAIL", { ativa: true, severidade_minima: "NORMAL" }],
    ["EMAIL", { ativa: "sim", severidade_minima: "ALERTA" }],
  ])("recusa preferência inválida %#", async (canal, preferencia) => {
    await expect(
      mockSaveNotificationPreference(canal, preferencia),
    ).rejects.toMatchObject({ status: 422 });
  });

  it("avisa quando o navegador não deixa salvar", async () => {
    const setItem = vi
      .spyOn(Storage.prototype, "setItem")
      .mockImplementation(() => {
        throw new Error("cheio");
      });
    await expect(
      mockSaveNotificationPreference("EMAIL", {
        ativa: false,
        severidade_minima: "ALERTA",
      }),
    ).rejects.toBeInstanceOf(ApiError);
    setItem.mockRestore();
  });
});

describe("locais da conta simulada", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  async function sessao() {
    const { token } = await mockCadastrar({
      nome: "Ana",
      email: "ana@exemplo.com",
      senha: "senha-segura",
    });
    return token;
  }

  const CASA = {
    rotulo: " Casa ",
    latitude: -23.5,
    longitude: -46.6,
    raio_km: 5,
  };

  it("cria, lista, edita e remove locais", async () => {
    const token = await sessao();
    const criado = await mockCriarLocal(token, CASA);
    expect(criado).toMatchObject({
      rotulo: "Casa",
      raio_km: 5,
      nome_local: null,
    });
    await expect(mockListarLocais(token)).resolves.toEqual([criado]);

    const editado = await mockAtualizarLocal(token, criado.id, {
      rotulo: "Lar",
      raio_km: 20,
    });
    expect(editado).toMatchObject({
      id: criado.id,
      rotulo: "Lar",
      raio_km: 20,
    });

    await expect(mockRemoverLocal(token, criado.id)).resolves.toBeNull();
    await expect(mockListarLocais(token)).resolves.toEqual([]);
    await expect(mockRemoverLocal(token, criado.id)).rejects.toMatchObject({
      status: 404,
    });
  });

  it("usa o raio padrão da API e respeita o limite por conta", async () => {
    const token = await sessao();
    const { raio_km } = await mockCriarLocal(token, {
      ...CASA,
      raio_km: undefined,
    });
    expect(raio_km).toBe(10);
    for (let indice = 1; indice < 20; indice += 1) {
      await mockCriarLocal(token, CASA);
    }
    await expect(mockCriarLocal(token, CASA)).rejects.toMatchObject({
      status: 422,
      message: "cada conta pode ter no máximo 20 locais salvos",
    });
  });

  it.each([
    [{ ...CASA, rotulo: "  " }, /nome do local/],
    [{ ...CASA, latitude: Number.NaN }, /Coordenadas/],
    [{ ...CASA, raio_km: 0 }, /raio do local/],
    [{ ...CASA, raio_km: 51 }, /raio do local/],
  ])("valida os dados do local %#", async (local, mensagem) => {
    const token = await sessao();
    await expect(mockCriarLocal(token, local)).rejects.toMatchObject({
      status: 422,
      message: expect.stringMatching(mensagem),
    });
  });

  it("exige a sessão simulada e tolera armazenamento corrompido", async () => {
    await expect(mockListarLocais("outro")).rejects.toMatchObject({
      status: 401,
    });
    const token = await sessao();
    localStorage.setItem("aquaWatchMockLocais", "{");
    await expect(mockListarLocais(token)).resolves.toEqual([]);
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("cheio");
    });
    await expect(mockCriarLocal(token, CASA)).rejects.toMatchObject({
      status: 500,
    });
    vi.restoreAllMocks();
  });
});
