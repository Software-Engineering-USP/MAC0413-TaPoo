import { afterEach, describe, expect, it, vi } from "vitest";
import alertasSimulados from "../mocks/alertas.json";

async function importarCliente({
  mocks = false,
  apiUrl = "https://api.test/",
} = {}) {
  vi.resetModules();
  vi.stubEnv("VITE_USAR_MOCKS", String(mocks));
  vi.stubEnv("VITE_API_URL", apiUrl);
  return import("./cliente");
}

function respostaJson(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(body),
  };
}

describe("cliente HTTP da API", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("monta consultas com URL limpa, parâmetros opcionais e codificação", async () => {
    const fetchMock = vi.fn().mockResolvedValue(respostaJson([]));
    vi.stubGlobal("fetch", fetchMock);
    const api = await importarCliente({ apiUrl: "https://api.test///" });

    await api.listarEstacoes({ texto: "  tiete  ", uf: "SP" });
    const [url, options] = fetchMock.mock.calls[0];
    expect(String(url)).toBe(
      "https://api.test/estacoes?q=tiete&uf=SP&apenas_telemetricas=false",
    );
    expect(options.signal).toBeUndefined();
    expect(api.usaApiReal).toBe(true);
  });

  it("usa a origem atual quando VITE_API_URL é relativa", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(respostaJson({ status: "ok" })),
    );
    const api = await importarCliente({ apiUrl: "/api" });
    await api.verificarSaude();
    const [url, options] = fetch.mock.calls[0];
    expect(String(url)).toBe(`${window.location.origin}/api/health`);
    expect(options.signal).toBeUndefined();
  });

  it.each([
    [{ detail: "Credenciais inválidas" }, "Credenciais inválidas"],
    [
      { detail: [{ msg: "UF inválida" }, { msg: "Nome inválido" }] },
      "UF inválida Nome inválido",
    ],
    [null, "A API retornou um erro (HTTP 503)."],
  ])("converte erros HTTP em ApiError %#", async (body, message) => {
    const response = {
      ok: false,
      status: 503,
      json: vi.fn().mockResolvedValue(body),
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
    const { listarAlertasAtivos, ApiError } = await importarCliente();

    await expect(listarAlertasAtivos()).rejects.toMatchObject({
      name: "ApiError",
      status: 503,
      message,
    });
    expect(ApiError).toBeDefined();
  });

  it("usa mensagem HTTP se a resposta de erro não contiver JSON", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 500,
        json: vi.fn().mockRejectedValue(new Error("bad json")),
      }),
    );
    const { obterEstacao } = await importarCliente();
    await expect(obterEstacao(42)).rejects.toMatchObject({
      message: "A API retornou um erro (HTTP 500).",
    });
  });

  it("encerra sessão em 401 autenticado, mas preserva erro de credenciais no login", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(respostaJson({ detail: "Não autorizado" }, 401));
    vi.stubGlobal("fetch", fetchMock);
    const api = await importarCliente();
    const aoExpirarSessao = vi.fn();
    const removerCallback =
      api.registrarCallbackSessaoExpirada(aoExpirarSessao);

    await expect(api.obterConta("token-expirado")).rejects.toMatchObject({
      status: 401,
    });
    expect(aoExpirarSessao).toHaveBeenCalledOnce();
    expect(aoExpirarSessao).toHaveBeenCalledWith("token-expirado");

    aoExpirarSessao.mockClear();
    await expect(
      api.entrarConta({ email: "ana@example.com", senha: "senha" }),
    ).rejects.toMatchObject({ status: 401 });
    expect(aoExpirarSessao).not.toHaveBeenCalled();

    removerCallback();
    await expect(api.obterConta("outro-token")).rejects.toMatchObject({
      status: 401,
    });
    expect(aoExpirarSessao).not.toHaveBeenCalled();
  });

  it("chama os endpoints de estação, medições, município, alertas e chuva mensal", async () => {
    const fetchMock = vi.fn().mockResolvedValue(respostaJson({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);
    const api = await importarCliente();
    const signal = new AbortController().signal;

    await api.verificarSaude({ signal });
    await api.obterMetadados({ signal });
    await api.listarEstacoesProximas({ lat: -23.5, lon: -46.6, raioKm: 5 });
    await api.obterEstacao("123");
    await api.obterLimitesEstacao("123");
    await api.obterChuvaMensal("123");
    await api.listarMedicoesEstacao("123", {
      grandeza: "NIVEL",
      inicio: "2026-01-01",
      fim: "2026-01-02",
    });
    await api.obterSituacaoMunicipio("SP", "São Paulo");
    await api.listarAlertasAtivos();
    await api.listarAlertasAtivos({ uf: "RJ" });
    await api.listarHistoricoAlertasEstacao("123", { limite: 10 });

    const urls = fetchMock.mock.calls.map(([url]) => String(url));
    expect(urls).toEqual([
      "https://api.test/health",
      "https://api.test/metadados",
      "https://api.test/estacoes/proximas?lat=-23.5&lon=-46.6&raio_km=5",
      "https://api.test/estacoes/123",
      "https://api.test/estacoes/123/limites",
      "https://api.test/estacoes/123/chuva-mensal",
      "https://api.test/estacoes/123/medicoes?grandeza=NIVEL&inicio=2026-01-01&fim=2026-01-02",
      "https://api.test/municipios/SP/S%C3%A3o%20Paulo/situacao",
      "https://api.test/alertas",
      "https://api.test/alertas?uf=RJ",
      "https://api.test/estacoes/123/alertas?limite=10",
    ]);
    expect(fetchMock.mock.calls[0][1].signal).toBe(signal);
  });

  it("envia cadastro, login, consulta de perfil e logout autenticados", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        respostaJson({ token: "token-teste", usuario: { id: "1" } }),
      );
    vi.stubGlobal("fetch", fetchMock);
    const api = await importarCliente();

    await api.cadastrarConta({
      nome: "Ana",
      email: "ana@example.com",
      senha: "senha-segura",
    });
    await api.entrarConta({ email: "ana@example.com", senha: "senha-segura" });
    await api.obterConta("token-teste");
    await api.encerrarSessaoConta("token-teste");

    expect(fetchMock).toHaveBeenCalledTimes(4);
    expect(fetchMock.mock.calls[0][0].pathname).toBe("/auth/cadastro");
    expect(fetchMock.mock.calls[0][1]).toMatchObject({
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        nome: "Ana",
        email: "ana@example.com",
        senha: "senha-segura",
      }),
    });
    expect(fetchMock.mock.calls[1][0].pathname).toBe("/auth/login");
    expect(fetchMock.mock.calls[2][0].pathname).toBe("/auth/me");
    expect(fetchMock.mock.calls[2][1].headers.Authorization).toBe(
      "Bearer token-teste",
    );
    expect(fetchMock.mock.calls[3][0].pathname).toBe("/auth/logout");
    expect(fetchMock.mock.calls[3][1]).toMatchObject({
      method: "POST",
      headers: { Authorization: "Bearer token-teste" },
    });
  });

  it("encaminha chamadas para os mocks quando a flag está ligada", async () => {
    const api = await importarCliente({ mocks: true });
    expect(api.usaApiReal).toBe(false);
    await expect(api.verificarSaude()).resolves.toEqual({ status: "ok" });
    await expect(api.listarEstacoes({ texto: "tiete" })).resolves.toHaveLength(
      1,
    );
    await expect(api.obterEstacao(90000001)).resolves.toMatchObject({
      codigo: 90000001,
    });
    await expect(api.obterLimitesEstacao(90000001)).resolves.toHaveLength(1);
    await expect(api.obterChuvaMensal(90000001)).resolves.toMatchObject({
      classificacao: "ACIMA",
    });
    await expect(
      api.listarMedicoesEstacao(90000001, { grandeza: "NIVEL" }),
    ).resolves.toMatchObject({ grandeza: "NIVEL" });
    await expect(
      api.obterSituacaoMunicipio("SP", "São Paulo"),
    ).resolves.toMatchObject({
      uf: "SP",
    });
    await expect(api.listarAlertasAtivos()).resolves.toHaveLength(
      alertasSimulados.length,
    );
    await expect(
      api.listarHistoricoAlertasEstacao(90000001),
    ).resolves.toHaveLength(1);
    const demoSession = await api.cadastrarConta({
      nome: "Demo",
      email: "demo@example.com",
      senha: "senha-ficticia",
    });
    await expect(api.obterConta(demoSession.token)).resolves.toMatchObject({
      email: "demo@example.com",
    });
    await expect(
      api.encerrarSessaoConta(demoSession.token),
    ).resolves.toBeNull();
  });
});

describe("cliente HTTP de preferências de notificação", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("lê e salva preferências na API real", async () => {
    const preferencia = {
      canal: "EMAIL",
      ativa: true,
      severidade_minima: "ALERTA",
    };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(respostaJson([preferencia]))
      .mockResolvedValueOnce(respostaJson(preferencia));
    vi.stubGlobal("fetch", fetchMock);
    const api = await importarCliente();

    await expect(api.listarPreferenciasNotificacao("tkn")).resolves.toEqual([
      preferencia,
    ]);
    expect(String(fetchMock.mock.calls[0][0])).toBe(
      "https://api.test/me/notificacoes",
    );

    await api.salvarPreferenciaNotificacao("tkn", "EMAIL", {
      ativa: true,
      severidade_minima: "ALERTA",
    });
    const [url, options] = fetchMock.mock.calls[1];
    expect(String(url)).toBe("https://api.test/me/notificacoes/EMAIL");
    expect(options.method).toBe("PUT");
    expect(options.headers.Authorization).toBe("Bearer tkn");
  });

  it("usa a preferência simulada quando os mocks estão ligados", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const api = await importarCliente({ mocks: true });

    await api.salvarPreferenciaNotificacao("tkn", "EMAIL", {
      ativa: true,
      severidade_minima: "EMERGENCIA",
    });
    await expect(api.listarPreferenciasNotificacao("tkn")).resolves.toEqual([
      expect.objectContaining({ ativa: true, severidade_minima: "EMERGENCIA" }),
    ]);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("cliente HTTP dos locais da conta", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("lista, cria, edita e remove com o token da sessão", async () => {
    const local = { id: "l 1", rotulo: "Casa" };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(respostaJson([local]))
      .mockResolvedValueOnce(respostaJson(local, 201))
      .mockResolvedValueOnce(respostaJson(local))
      .mockResolvedValueOnce({ ok: true, status: 204, json: vi.fn() });
    vi.stubGlobal("fetch", fetchMock);
    const api = await importarCliente();

    await expect(api.listarLocaisConta("tkn")).resolves.toEqual([local]);
    await api.criarLocalConta("tkn", { rotulo: "Casa", raio_km: 5 });
    await api.atualizarLocalConta("tkn", "l 1", { raio_km: 10 });
    await expect(api.removerLocalConta("tkn", "l 1")).resolves.toBeNull();

    const chamadas = fetchMock.mock.calls.map(([url, opcoes]) => [
      String(url),
      opcoes.method,
      opcoes.headers.Authorization,
      opcoes.body,
    ]);
    expect(chamadas).toEqual([
      ["https://api.test/me/locais", "GET", "Bearer tkn", undefined],
      [
        "https://api.test/me/locais",
        "POST",
        "Bearer tkn",
        JSON.stringify({ rotulo: "Casa", raio_km: 5 }),
      ],
      [
        "https://api.test/me/locais/l%201",
        "PATCH",
        "Bearer tkn",
        JSON.stringify({ raio_km: 10 }),
      ],
      ["https://api.test/me/locais/l%201", "DELETE", "Bearer tkn", undefined],
    ]);
  });

  it("no modo de demonstração, usa os mocks sem rede", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const api = await importarCliente({ mocks: true });
    await expect(api.listarLocaisConta("sem-sessao")).rejects.toMatchObject({
      status: 401,
    });
    await expect(
      api.criarLocalConta("sem-sessao", { rotulo: "Casa" }),
    ).rejects.toMatchObject({ status: 401 });
    await expect(
      api.atualizarLocalConta("sem-sessao", "x", {}),
    ).rejects.toMatchObject({ status: 401 });
    await expect(
      api.removerLocalConta("sem-sessao", "x"),
    ).rejects.toMatchObject({ status: 401 });
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
