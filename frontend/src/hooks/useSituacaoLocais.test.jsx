import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RAIO_LOCAL_KM } from "../situacaoLocal";
import useSituacaoLocais from "./useSituacaoLocais";

const listarEstacoesProximas = vi.fn();

vi.mock("../api/cliente", () => ({
  listarEstacoesProximas: (...args) => listarEstacoesProximas(...args),
}));

describe("useSituacaoLocais", () => {
  beforeEach(() => listarEstacoesProximas.mockReset());

  it("busca e resume a situação para cada local salvo", async () => {
    listarEstacoesProximas.mockResolvedValue([
      { severidade: "NORMAL", severidade_rotulo: "Normal" },
      { severidade: "ALERTA", severidade_rotulo: "Alerta" },
    ]);
    const places = [
      { name: "Casa", center: [-23.5, -46.6], zoom: 15 },
      { name: "Trabalho", center: [-23.6, -46.7], zoom: 14 },
    ];
    const { result } = renderHook(() => useSituacaoLocais(places));

    await waitFor(() =>
      expect(result.current["-23.5,-46.6"]).toMatchObject({
        estado: "ok",
        severidade: "ALERTA",
      }),
    );
    expect(result.current["-23.6,-46.7"].estado).toBe("ok");
    expect(listarEstacoesProximas).toHaveBeenCalledWith(
      expect.objectContaining({
        lat: -23.5,
        lon: -46.6,
        raioKm: RAIO_LOCAL_KM,
      }),
    );
  });

  it("converte resultado vazio e falhas para seus estados correspondentes", async () => {
    listarEstacoesProximas
      .mockResolvedValueOnce([])
      .mockRejectedValueOnce(new Error("offline"));
    const places = [
      { name: "Vazio", center: [-23.5, -46.6], zoom: 15 },
      { name: "Erro", center: [-23.6, -46.7], zoom: 14 },
    ];
    const { result } = renderHook(() => useSituacaoLocais(places));

    await waitFor(() =>
      expect(result.current["-23.6,-46.7"]?.estado).toBe("erro"),
    );
    expect(result.current["-23.5,-46.6"]).toEqual({
      estado: "sem-estacoes",
      raioKm: 5,
    });
  });

  it("remove situações obsoletas quando a lista de locais muda", async () => {
    listarEstacoesProximas.mockResolvedValue([]);
    const first = { name: "A", center: [1, 2], zoom: 10 };
    const second = { name: "B", center: [3, 4], zoom: 10 };
    const { result, rerender } = renderHook(
      ({ places }) => useSituacaoLocais(places),
      {
        initialProps: { places: [first, second] },
      },
    );
    await waitFor(() => expect(Object.keys(result.current)).toHaveLength(2));
    rerender({ places: [second] });
    await waitFor(() => expect(Object.keys(result.current)).toEqual(["3,4"]));
  });
});

describe("useSituacaoLocais com raio por local", () => {
  it("consulta cada local com o raio dele", async () => {
    listarEstacoesProximas.mockResolvedValue([]);
    const places = [
      { name: "Perto", center: [-23.5, -46.6], zoom: 14 },
      { name: "Longe", center: [-23.5, -46.6], zoom: 11, raioKm: 20 },
    ];
    const { result } = renderHook(() => useSituacaoLocais(places));
    await waitFor(() =>
      expect(result.current["-23.5,-46.6@20"]).toEqual({
        estado: "sem-estacoes",
        raioKm: 20,
      }),
    );
    expect(listarEstacoesProximas).toHaveBeenCalledWith(
      expect.objectContaining({ lat: -23.5, lon: -46.6, raioKm: 20 }),
    );
    expect(listarEstacoesProximas).toHaveBeenCalledWith(
      expect.objectContaining({ raioKm: RAIO_LOCAL_KM }),
    );
  });
});
