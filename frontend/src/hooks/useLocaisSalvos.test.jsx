import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defaultSavedPlaces } from "../mapData";
import useLocaisSalvos, {
  localDaConta,
  mensagemDeErro,
  zoomParaRaio,
} from "./useLocaisSalvos";

const {
  listarLocaisConta,
  criarLocalConta,
  atualizarLocalConta,
  removerLocalConta,
} = vi.hoisted(() => ({
  listarLocaisConta: vi.fn(),
  criarLocalConta: vi.fn(),
  atualizarLocalConta: vi.fn(),
  removerLocalConta: vi.fn(),
}));

vi.mock("../api/cliente", () => ({
  listarLocaisConta,
  criarLocalConta,
  atualizarLocalConta,
  removerLocalConta,
}));

const CONTA = { id: "u1", nome: "Ana" };
const CASA_API = {
  id: "l1",
  rotulo: "Casa",
  latitude: -23.5,
  longitude: -46.6,
  raio_km: 10,
};
const CASA_NAVEGADOR = {
  name: "Casa",
  center: [-23.5, -46.6],
  zoom: 15,
  raioKm: 5,
};
const SITIO = { name: "Sítio", center: [-22, -47], zoom: 13 };

function erro(status, message) {
  return Object.assign(new Error(message), status ? { status } : {});
}

function criadoDe(corpo, id = `id-${corpo.rotulo}`) {
  return { id, ...corpo };
}

function renderLogado(props = { token: "tkn", conta: CONTA }) {
  return renderHook((atuais) => useLocaisSalvos(atuais), {
    initialProps: props,
  });
}

describe("useLocaisSalvos", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
    listarLocaisConta.mockResolvedValue([]);
    criarLocalConta.mockImplementation(async (_token, corpo) =>
      criadoDe(corpo),
    );
  });

  it("sem conta, usa e grava os locais deste navegador", async () => {
    const { result } = renderHook(() => useLocaisSalvos({}));
    expect(result.current.modo).toBe("navegador");
    expect(result.current.places).toEqual(defaultSavedPlaces);

    await act(() => result.current.adicionar(SITIO));
    const [primeiro] = result.current.places;
    await act(() =>
      result.current.editar(primeiro, { name: "USP", raioKm: 2 }),
    );
    await act(() => result.current.remover(result.current.places[1]));

    const gravados = JSON.parse(localStorage.getItem("aquaWatchSavedPlaces"));
    expect(gravados[0]).toMatchObject({ name: "USP", raioKm: 2 });
    expect(gravados.at(-1)).toEqual(SITIO);
    expect(gravados).toHaveLength(defaultSavedPlaces.length);
    expect(criarLocalConta).not.toHaveBeenCalled();
    expect(listarLocaisConta).not.toHaveBeenCalled();
  });

  it("com conta, lista, cria, edita e remove pela API", async () => {
    listarLocaisConta.mockResolvedValue([CASA_API]);
    atualizarLocalConta.mockResolvedValue({
      ...CASA_API,
      rotulo: "Lar",
      raio_km: 20,
    });
    removerLocalConta.mockResolvedValue(null);
    const { result } = renderLogado();

    expect(result.current.modo).toBe("conta");
    await waitFor(() => expect(result.current.estado).toBe("pronto"));
    expect(listarLocaisConta).toHaveBeenCalledWith("tkn");
    expect(result.current.places).toEqual([localDaConta(CASA_API)]);

    await act(() => result.current.adicionar({ ...SITIO, raioKm: 50 }));
    expect(criarLocalConta).toHaveBeenCalledWith("tkn", {
      rotulo: "Sítio",
      latitude: -22,
      longitude: -47,
      raio_km: 50,
    });
    // O zoom de quem salvou é mantido nesta sessão.
    expect(result.current.places[1]).toMatchObject({ name: "Sítio", zoom: 13 });

    await act(() =>
      result.current.editar(result.current.places[0], {
        name: "Lar",
        raioKm: 20,
      }),
    );
    expect(atualizarLocalConta).toHaveBeenCalledWith("tkn", "l1", {
      rotulo: "Lar",
      raio_km: 20,
    });
    expect(result.current.places[0]).toMatchObject({ name: "Lar", raioKm: 20 });

    await act(() => result.current.remover(result.current.places[0]));
    expect(removerLocalConta).toHaveBeenCalledWith("tkn", "l1");
    expect(result.current.places.map((place) => place.name)).toEqual(["Sítio"]);
  });

  it("sair da conta volta para os locais do navegador", async () => {
    listarLocaisConta.mockResolvedValue([CASA_API]);
    const { result, rerender } = renderLogado();
    await waitFor(() => expect(result.current.places).toHaveLength(1));

    rerender({ token: null, conta: null });
    expect(result.current.modo).toBe("navegador");
    expect(result.current.places).toEqual(defaultSavedPlaces);
  });

  it("não mostra locais da conta anterior enquanto carrega outra conta", async () => {
    let rejeitarBusca;
    listarLocaisConta.mockResolvedValueOnce([CASA_API]).mockImplementationOnce(
      () =>
        new Promise((_resolver, rejeitar) => {
          rejeitarBusca = rejeitar;
        }),
    );
    const { result, rerender } = renderLogado();
    await waitFor(() => expect(result.current.estado).toBe("pronto"));
    expect(result.current.places).toEqual([localDaConta(CASA_API)]);

    rerender({ token: "token-bia", conta: { id: "u2", nome: "Bia" } });
    expect(result.current.estado).toBe("carregando");
    expect(result.current.places).toEqual([]);

    await act(async () => rejeitarBusca(erro(503, "indisponível")));
    await waitFor(() => expect(result.current.estado).toBe("erro"));
    expect(result.current.places).toEqual([]);
  });

  it("oferece importar só o que a conta não tem, uma vez", async () => {
    localStorage.setItem(
      "aquaWatchSavedPlaces",
      JSON.stringify([CASA_NAVEGADOR, SITIO]),
    );
    listarLocaisConta.mockResolvedValue([CASA_API]);
    const { result } = renderLogado();

    await waitFor(() => expect(result.current.importacao.pendentes).toBe(1));
    let importados;
    await act(async () => {
      importados = await result.current.importacao.importar();
    });

    expect(importados).toBe(1);
    expect(criarLocalConta).toHaveBeenCalledTimes(1);
    expect(criarLocalConta).toHaveBeenCalledWith(
      "tkn",
      expect.objectContaining({ rotulo: "Sítio", raio_km: 5 }),
    );
    expect(result.current.importacao.pendentes).toBe(0);
    expect(result.current.places.map((place) => place.name)).toEqual([
      "Casa",
      "Sítio",
    ]);
    expect(localStorage.getItem("aquaWatchImportacaoLocais:u1")).toBe(
      "importados",
    );
    // Os locais do navegador não são apagados.
    expect(
      JSON.parse(localStorage.getItem("aquaWatchSavedPlaces")),
    ).toHaveLength(2);
  });

  it("importação parcial mantém a oferta só com os que faltam e tenta de novo", async () => {
    const praia = { ...SITIO, name: "Praia", center: [-24, -46] };
    localStorage.setItem(
      "aquaWatchSavedPlaces",
      JSON.stringify([SITIO, praia]),
    );
    criarLocalConta
      .mockImplementationOnce(async (_token, corpo) => criadoDe(corpo))
      .mockRejectedValueOnce(erro(undefined, "Failed to fetch"));
    const { result } = renderLogado();
    await waitFor(() => expect(result.current.importacao.pendentes).toBe(2));

    let importados;
    await act(async () => {
      importados = await result.current.importacao.importar();
    });

    expect(importados).toBe(1);
    expect(result.current.erro).toMatch(/Sem conexão com o servidor/);
    expect(result.current.erro).toMatch(/1 de 2 foram importados/);
    // O que entrou sai da lista; a oferta continua para o restante.
    expect(result.current.importacao.pendentes).toBe(1);
    expect(result.current.importacao.importando).toBe(false);
    expect(localStorage.getItem("aquaWatchImportacaoLocais:u1")).toBeNull();

    await act(async () => {
      importados = await result.current.importacao.importar();
    });

    expect(importados).toBe(1);
    expect(criarLocalConta).toHaveBeenCalledTimes(3);
    expect(criarLocalConta).toHaveBeenLastCalledWith(
      "tkn",
      expect.objectContaining({ rotulo: "Praia" }),
    );
    expect(result.current.erro).toBe("");
    expect(result.current.importacao.pendentes).toBe(0);
    expect(result.current.places.map((place) => place.name)).toEqual([
      "Sítio",
      "Praia",
    ]);
    expect(localStorage.getItem("aquaWatchImportacaoLocais:u1")).toBe(
      "importados",
    );
  });

  it("falha de rede antes de importar qualquer local mantém a oferta inteira", async () => {
    localStorage.setItem("aquaWatchSavedPlaces", JSON.stringify([SITIO]));
    criarLocalConta.mockRejectedValueOnce(erro(undefined, "Failed to fetch"));
    const { result, rerender } = renderLogado();
    await waitFor(() => expect(result.current.importacao.pendentes).toBe(1));

    await act(() => result.current.importacao.importar());

    expect(result.current.erro).toMatch(/0 de 1 foram importados/);
    expect(result.current.importacao.pendentes).toBe(1);
    expect(localStorage.getItem("aquaWatchImportacaoLocais:u1")).toBeNull();

    // A oferta também continua depois de recarregar a sessão.
    rerender({ token: "tkn2", conta: CONTA });
    await waitFor(() => expect(result.current.importacao.pendentes).toBe(1));
  });

  it("dispensar a oferta é lembrado para a conta", async () => {
    localStorage.setItem("aquaWatchSavedPlaces", JSON.stringify([SITIO]));
    const { result, unmount } = renderLogado();
    await waitFor(() => expect(result.current.importacao.pendentes).toBe(1));

    act(() => result.current.importacao.dispensar());
    expect(result.current.importacao.pendentes).toBe(0);
    unmount();

    const { result: depois } = renderLogado();
    await waitFor(() => expect(depois.current.estado).toBe("pronto"));
    expect(depois.current.importacao.pendentes).toBe(0);
    expect(await depois.current.importacao.importar()).toBe(0);
  });

  it("sem nada a importar no primeiro login, a oferta não aparece depois", async () => {
    localStorage.setItem(
      "aquaWatchSavedPlaces",
      JSON.stringify([CASA_NAVEGADOR]),
    );
    listarLocaisConta.mockResolvedValue([CASA_API]);
    const { result } = renderLogado();
    await waitFor(() =>
      expect(localStorage.getItem("aquaWatchImportacaoLocais:u1")).toBe(
        "sem-pendentes",
      ),
    );

    // Remover a Casa da conta não faz a oferta de importá-la de volta aparecer.
    removerLocalConta.mockResolvedValue(null);
    await act(() => result.current.remover(result.current.places[0]));
    expect(result.current.importacao.pendentes).toBe(0);
  });

  it("mostra erro ao carregar e ao salvar, e limpa o aviso", async () => {
    listarLocaisConta.mockRejectedValueOnce(erro(undefined, "Failed to fetch"));
    const { result } = renderLogado();
    await waitFor(() => expect(result.current.estado).toBe("erro"));
    expect(result.current.erro).toBe(
      "Sem conexão com o servidor: não foi possível carregar os locais da conta. Tente de novo.",
    );

    criarLocalConta.mockRejectedValueOnce(erro(500, "falha interna"));
    let salvo;
    await act(async () => {
      salvo = await result.current.adicionar(SITIO);
    });
    expect(salvo).toBe(false);
    expect(result.current.erro).toBe(
      "Não foi possível salvar o local: falha interna",
    );

    act(() => result.current.limparErro());
    expect(result.current.erro).toBe("");
  });
});

describe("auxiliares dos locais da conta", () => {
  it.each([
    [1, 15],
    [2, 14],
    [5, 13],
    [10, 12],
    [20, 11],
    [50, 10],
  ])("raio de %s km mostra o mapa no zoom %s", (raio, zoom) => {
    expect(zoomParaRaio(raio)).toBe(zoom);
  });

  it.each([
    [erro(401, "x"), /sessão expirou/],
    [
      erro(422, "cada conta pode ter no máximo 20 locais salvos"),
      /^Cada conta pode ter no máximo 20 locais salvos\. Remova um local/,
    ],
    [
      erro(422, "rótulo inválido"),
      /^Não foi possível salvar: rótulo inválido$/,
    ],
    [erro(undefined, "Failed to fetch"), /^Sem conexão com o servidor/],
  ])("traduz o erro %#", (error, mensagem) => {
    expect(mensagemDeErro(error, "salvar")).toMatch(mensagem);
  });
});
