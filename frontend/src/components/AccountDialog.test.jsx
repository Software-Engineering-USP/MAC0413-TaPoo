import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AccountDialog from "./AccountDialog";

const apiConfig = vi.hoisted(() => ({ usaApiReal: true }));

vi.mock("../api/cliente", () => apiConfig);
vi.mock("./NotificationSettings", () => ({
  default: ({ token, email }) => (
    <p>
      Preferências de {email} com {token}
    </p>
  ),
}));

function props(overrides = {}) {
  return {
    open: true,
    account: null,
    token: null,
    sessionStatus: "desconectada",
    statusMessage: "",
    onClose: vi.fn(),
    onAuthenticate: vi.fn().mockResolvedValue(undefined),
    onSignOut: vi.fn(),
    onRetrySession: vi.fn(),
    ...overrides,
  };
}

function clickSubmit() {
  fireEvent.click(document.querySelector("form button[type='submit']"));
}

describe("AccountDialog", () => {
  beforeEach(() => {
    apiConfig.usaApiReal = true;
  });

  it("não renderiza quando está fechado e foca o e-mail ao abrir", () => {
    const dialogProps = props({ open: false });
    const { rerender } = render(<AccountDialog {...dialogProps} />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    rerender(<AccountDialog {...dialogProps} open />);
    expect(
      screen.getByRole("dialog", { name: "Acesse sua conta" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("E-mail")).toHaveFocus();
  });

  it("troca para cadastro, mostra os requisitos e limpa erro após nova tentativa", async () => {
    const onAuthenticate = vi
      .fn()
      .mockRejectedValueOnce(new Error("Credenciais inválidas"))
      .mockResolvedValueOnce(undefined);
    render(<AccountDialog {...props({ onAuthenticate })} />);

    fireEvent.change(screen.getByLabelText("E-mail"), {
      target: { value: "pessoa@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Senha"), {
      target: { value: "senha-incorreta" },
    });
    clickSubmit();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Credenciais inválidas",
    );

    fireEvent.click(screen.getByRole("button", { name: "Criar conta" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Nome")).toBeInTheDocument();
    expect(screen.getByLabelText(/Senha/)).toHaveAttribute(
      "autocomplete",
      "new-password",
    );
    expect(
      screen.getByText("Use pelo menos 8 caracteres."),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Nome"), {
      target: { value: "Pessoa" },
    });
    fireEvent.change(screen.getByLabelText(/Senha/), {
      target: { value: "senha-segura" },
    });
    clickSubmit();
    await waitFor(() => expect(onAuthenticate).toHaveBeenCalledTimes(2));
    expect(onAuthenticate).toHaveBeenLastCalledWith({
      mode: "cadastro",
      name: "Pessoa",
      email: "pessoa@example.com",
      password: "senha-segura",
    });
  });

  it("mostra modo demonstração e indica que o envio está em andamento", async () => {
    apiConfig.usaApiReal = false;
    let terminarAutenticacao;
    const onAuthenticate = vi.fn(
      () => new Promise((resolve) => (terminarAutenticacao = resolve)),
    );
    render(<AccountDialog {...props({ onAuthenticate })} />);
    expect(screen.getByText(/Modo demonstração/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("E-mail"), {
      target: { value: "pessoa@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Senha"), {
      target: { value: "senha" },
    });
    clickSubmit();
    expect(
      await screen.findByRole("button", { name: "Aguarde…" }),
    ).toBeDisabled();

    terminarAutenticacao();
    await waitFor(() =>
      expect(screen.queryByText("Aguarde…")).not.toBeInTheDocument(),
    );
  });

  it("permite recuperar uma sessão indisponível e bloqueia nova tentativa enquanto verifica", () => {
    const onRetrySession = vi.fn();
    const onSignOut = vi.fn();
    const dialogProps = props({
      token: "token-salvo",
      sessionStatus: "verificando",
      statusMessage: "Verificando sua sessão…",
      onRetrySession,
      onSignOut,
    });
    const { rerender } = render(<AccountDialog {...dialogProps} />);
    expect(
      screen.getByRole("dialog", { name: "Verificar sessão" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Verificando…" })).toBeDisabled();
    expect(
      screen.getByRole("heading", { name: "Verificar sessão" }),
    ).toHaveFocus();

    rerender(
      <AccountDialog
        {...dialogProps}
        sessionStatus="indisponivel"
        statusMessage="Servidor indisponível"
      />,
    );
    const retryButton = screen.getByRole("button", {
      name: "Tentar novamente",
    });
    expect(retryButton).toHaveFocus();
    fireEvent.click(retryButton);
    expect(onRetrySession).toHaveBeenCalledOnce();
    fireEvent.click(screen.getByRole("button", { name: "Sair da conta" }));
    expect(onSignOut).toHaveBeenCalledOnce();
    expect(screen.getByText("Servidor indisponível")).toBeInTheDocument();
  });

  it("exibe a conta, permite sair e fecha com Escape ou pelo botão", () => {
    const onClose = vi.fn();
    const onSignOut = vi.fn();
    const dialogProps = props({
      account: { nome: "Pessoa", email: "pessoa@example.com" },
      statusMessage: "Sessão ativa",
      onClose,
      onSignOut,
    });
    const { rerender } = render(<AccountDialog {...dialogProps} />);
    expect(
      screen.getByRole("dialog", { name: "Sua conta" }),
    ).toBeInTheDocument();
    expect(screen.getByText("pessoa@example.com")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Sair da conta" }));
    expect(onSignOut).toHaveBeenCalledOnce();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledOnce();
    rerender(<AccountDialog {...dialogProps} open={false} />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    const closeProps = props({ onClose });
    const reopened = render(<AccountDialog {...closeProps} />);
    fireEvent.click(screen.getByRole("button", { name: "Fechar conta" }));
    expect(onClose).toHaveBeenCalledTimes(2);
    reopened.unmount();
  });

  it("alterna entre Conta e Notificações e volta para Conta ao reabrir", () => {
    const dialogProps = props({
      account: { nome: "Pessoa", email: "pessoa@example.com" },
      token: "tkn",
    });
    const { rerender } = render(<AccountDialog {...dialogProps} />);
    expect(screen.getByRole("button", { name: "Conta" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );

    fireEvent.click(screen.getByRole("button", { name: "Notificações" }));
    expect(
      screen.getByText("Preferências de pessoa@example.com com tkn"),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Sair da conta" }),
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Fechar conta" }));
    rerender(<AccountDialog {...dialogProps} open={false} />);
    rerender(<AccountDialog {...dialogProps} />);
    expect(screen.getByRole("button", { name: "Conta" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(
      screen.getByRole("button", { name: "Sair da conta" }),
    ).toBeInTheDocument();
  });
});
