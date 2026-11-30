import { describe, expect, it } from "vitest";
import alertasSimulados from "../mocks/alertas.json";
import estacoesSimuladas from "../mocks/estacoes.json";
import {
  mockGetMetadata,
  mockGetMonthlyRain,
  mockGetMunicipalitySituation,
  mockGetStation,
  mockGetStationLimits,
  mockHealth,
  mockListActiveAlerts,
  mockListNearbyStations,
  mockListStationAlertHistory,
  mockListStationMeasurements,
  mockListStations,
} from "./mocks";
import { ApiError } from "./erros";

describe("API simulada", () => {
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
    ]);
    await expect(
      mockGetMunicipalitySituation("ZZ", "Cidade inexistente"),
    ).rejects.toMatchObject({ status: 404 });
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
});
