import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
  cadastrarConta: vi.fn(),
  encerrarSessaoConta: vi.fn(),
  entrarConta: vi.fn(),
  obterConta: vi.fn(),
  registrarCallbackSessaoExpirada: vi.fn(() => vi.fn()),
}));

vi.mock("../api/cliente", () => api);

import useSessao from "./useSessao";

const perfil = { id: "1", nome: "Pessoa", email: "pessoa@example.com" };

describe("useSessao", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
    api.cadastrarConta.mockResolvedValue({
      token: "token-cadastro",
      usuario: perfil,
    });
    api.entrarConta.mockResolvedValue({
      token: "token-login",
      usuario: perfil,
    });
    api.obterConta.mockResolvedValue(perfil);
    api.encerrarSessaoConta.mockResolvedValue(null);
  });

  it("começa desconectado e cadastra com nome e e-mail normalizados", async () => {
    const { result } = renderHook(() => useSessao());
    expect(result.current.estado).toBe("desconectada");
    await act(async () => {
      await result.current.autenticar({
        mode: "cadastro",
        name: " Pessoa ",
        email: " pessoa@example.com ",
        password: "senha-segura",
      });
    });

    expect(api.cadastrarConta).toHaveBeenCalledWith({
      nome: "Pessoa",
      email: "pessoa@example.com",
      senha: "senha-segura",
    });
    expect(result.current).toMatchObject({
      conta: perfil,
      token: "token-cadastro",
      estado: "ativa",
      mensagem: expect.stringContaining("Conta conectada"),
    });
    expect(localStorage.getItem("aquaWatchSession")).toBe("token-cadastro");
  });

  it("entra e restaura um token salvo validando o perfil", async () => {
    const { result } = renderHook(() => useSessao());
    await act(async () => {
      await result.current.autenticar({
        mode: "entrar",
        name: "",
        email: " pessoa@example.com ",
        password: "senha",
      });
    });
    expect(api.entrarConta).toHaveBeenCalledWith({
      email: "pessoa@example.com",
      senha: "senha",
    });

    localStorage.setItem("aquaWatchSession", "token-restaurado");
    const restored = renderHook(() => useSessao());
    await waitFor(() => expect(restored.result.current.estado).toBe("ativa"));
    expect(api.obterConta).toHaveBeenCalledWith("token-restaurado");
    expect(restored.result.current.conta).toEqual(perfil);
    expect(restored.result.current.mensagem).toMatch(/Sessão ativa/);
  });

  it("remove token expirado e informa que a sessão precisa ser retomada", async () => {
    localStorage.setItem("aquaWatchSession", "expirado");
    api.obterConta.mockRejectedValueOnce(
      Object.assign(new Error("expirado"), { status: 401 }),
    );
    const { result } = renderHook(() => useSessao());

    await waitFor(() => expect(result.current.estado).toBe("desconectada"));
    expect(localStorage.getItem("aquaWatchSession")).toBeNull();
    expect(result.current.mensagem).toMatch(/sessão expirou/i);
  });

  it("encerra a sessão quando a API sinaliza 401 em uma rota autenticada", async () => {
    localStorage.setItem("aquaWatchSession", "token-expirado");
    const { result } = renderHook(() => useSessao());
    await waitFor(() => expect(result.current.estado).toBe("ativa"));
    const callbackExpiracao =
      api.registrarCallbackSessaoExpirada.mock.calls[0][0];

    act(() => callbackExpiracao("token-expirado"));

    expect(result.current.estado).toBe("desconectada");
    expect(result.current.conta).toBeNull();
    expect(localStorage.getItem("aquaWatchSession")).toBeNull();
    expect(result.current.mensagem).toMatch(/sessão expirou/i);
  });

  it("permite tentar novamente quando a validação falha por rede", async () => {
    localStorage.setItem("aquaWatchSession", "token-rede");
    api.obterConta
      .mockRejectedValueOnce(new Error("Servidor indisponível"))
      .mockResolvedValueOnce(perfil);
    const { result } = renderHook(() => useSessao());

    await waitFor(() => expect(result.current.estado).toBe("indisponivel"));
    expect(result.current.mensagem).toBe("Servidor indisponível");
    act(() => window.dispatchEvent(new Event("focus")));
    await waitFor(() => expect(result.current.estado).toBe("ativa"));
    expect(api.obterConta).toHaveBeenCalledTimes(2);
  });

  it("encerra a sessão local imediatamente e registra falha remota", async () => {
    localStorage.setItem("aquaWatchSession", "token-sair");
    const warning = vi.spyOn(console, "warn").mockImplementation(() => {});
    api.encerrarSessaoConta.mockRejectedValueOnce(new Error("offline"));
    const { result } = renderHook(() => useSessao());
    await waitFor(() => expect(result.current.estado).toBe("ativa"));

    act(() => result.current.sair());
    expect(result.current.estado).toBe("desconectada");
    expect(localStorage.getItem("aquaWatchSession")).toBeNull();
    await waitFor(() => expect(warning).toHaveBeenCalledOnce());
    expect(api.encerrarSessaoConta).toHaveBeenCalledWith("token-sair");
  });

  it("não chama logout remoto sem token e trata armazenamento indisponível", async () => {
    const { result } = renderHook(() => useSessao());
    act(() => result.current.sair());
    expect(api.encerrarSessaoConta).not.toHaveBeenCalled();

    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("storage blocked");
    });
    await act(async () => {
      await result.current.autenticar({
        mode: "entrar",
        name: "",
        email: "pessoa@example.com",
        password: "senha",
      });
    });
    expect(result.current.estado).toBe("ativa");
    expect(result.current.mensagem).toMatch(/não poderá ser restaurada/i);
  });
});
