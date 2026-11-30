import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import useMinhaLocalizacao from "./useMinhaLocalizacao";

const CHAVE = "aquaWatchLocalizacaoAtiva";

function stubGeolocalizacao() {
  const geo = {
    sucesso: null,
    falha: null,
    watchPosition: vi.fn((sucesso, falha) => {
      geo.sucesso = sucesso;
      geo.falha = falha;
      return 7;
    }),
    clearWatch: vi.fn(),
  };
  vi.stubGlobal("navigator", { ...navigator, geolocation: geo });
  return geo;
}

const leitura = {
  coords: { latitude: -23.5, longitude: -46.6, accuracy: 30 },
};

describe("useMinhaLocalizacao", () => {
  beforeEach(() => localStorage.clear());
  afterEach(() => vi.unstubAllGlobals());

  it("sem suporte no navegador, não liga e explica o motivo", () => {
    vi.stubGlobal("navigator", { ...navigator, geolocation: undefined });
    const { result } = renderHook(() => useMinhaLocalizacao());
    expect(result.current.suportada).toBe(false);
    act(() => result.current.ativar());
    expect(result.current.ativa).toBe(false);
    expect(result.current.erro).toBe(
      "Este navegador não oferece suporte à localização.",
    );
  });

  it("acompanha a posição enquanto ligada e lembra a escolha", () => {
    const geo = stubGeolocalizacao();
    const { result } = renderHook(() => useMinhaLocalizacao());
    expect(result.current.ativa).toBe(false);
    expect(geo.watchPosition).not.toHaveBeenCalled();

    act(() => result.current.ativar());
    expect(result.current.ativa).toBe(true);
    expect(localStorage.getItem(CHAVE)).toBe("true");
    expect(geo.watchPosition).toHaveBeenCalledOnce();

    act(() => geo.sucesso(leitura));
    expect(result.current.posicao).toEqual({
      lat: -23.5,
      lon: -46.6,
      precisao: 30,
    });

    act(() => result.current.desativar());
    expect(geo.clearWatch).toHaveBeenCalledWith(7);
    expect(result.current.posicao).toBeNull();
    expect(localStorage.getItem(CHAVE)).toBeNull();
  });

  it("volta ligada se estava ligada na última visita", () => {
    localStorage.setItem(CHAVE, "true");
    const geo = stubGeolocalizacao();
    const { result, unmount } = renderHook(() => useMinhaLocalizacao());
    expect(result.current.ativa).toBe(true);
    expect(geo.watchPosition).toHaveBeenCalledOnce();
    unmount();
    expect(geo.clearWatch).toHaveBeenCalledWith(7);
  });

  it("desliga quando a permissão é negada", () => {
    const geo = stubGeolocalizacao();
    const { result } = renderHook(() => useMinhaLocalizacao());
    act(() => result.current.ativar());
    act(() => geo.falha({ code: 1 }));
    expect(result.current.ativa).toBe(false);
    expect(result.current.erro).toMatch(/Permita o acesso/);
    expect(localStorage.getItem(CHAVE)).toBeNull();
  });

  it.each([
    [2, /Não foi possível determinar/],
    [3, /demorou demais/],
    [99, /Não foi possível obter sua localização/],
  ])("mantém ligada em erro temporário %s", (code, mensagem) => {
    const geo = stubGeolocalizacao();
    const { result } = renderHook(() => useMinhaLocalizacao());
    act(() => result.current.ativar());
    act(() => geo.falha({ code }));
    expect(result.current.ativa).toBe(true);
    expect(result.current.erro).toMatch(mensagem);

    // Uma leitura boa limpa o erro.
    act(() => geo.sucesso(leitura));
    expect(result.current.erro).toBe("");
  });

  it("funciona sem armazenamento local", () => {
    const geo = stubGeolocalizacao();
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("bloqueado");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("bloqueado");
    });
    const { result } = renderHook(() => useMinhaLocalizacao());
    expect(result.current.ativa).toBe(false);
    act(() => result.current.ativar());
    expect(result.current.ativa).toBe(true);
    expect(geo.watchPosition).toHaveBeenCalledOnce();
    vi.restoreAllMocks();
  });
});
