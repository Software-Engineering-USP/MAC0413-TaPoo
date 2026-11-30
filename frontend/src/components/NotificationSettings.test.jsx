import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import NotificationSettings from "./NotificationSettings";

const { listarPreferenciasNotificacao, salvarPreferenciaNotificacao } =
  vi.hoisted(() => ({
    listarPreferenciasNotificacao: vi.fn(),
    salvarPreferenciaNotificacao: vi.fn(),
  }));

vi.mock("../api/cliente", () => ({
  listarPreferenciasNotificacao,
  salvarPreferenciaNotificacao,
}));

const ativa = { canal: "EMAIL", ativa: true, severidade_minima: "EMERGENCIA" };

function renderSettings() {
  return render(<NotificationSettings token="tkn" email="ana@exemplo.com" />);
}

describe("NotificationSettings", () => {
  beforeEach(() => {
    listarPreferenciasNotificacao.mockReset();
    salvarPreferenciaNotificacao.mockReset();
  });

  it("carrega a preferência de e-mail da conta", async () => {
    listarPreferenciasNotificacao.mockResolvedValue([
      { canal: "OUTRO", ativa: false, severidade_minima: "ATENCAO" },
      ativa,
    ]);
    renderSettings();
    expect(screen.getByText("Carregando preferências…")).toBeInTheDocument();
    expect(screen.getByText(/ana@exemplo.com/)).toBeInTheDocument();

    await waitFor(() =>
      expect(screen.getByLabelText("Ativar avisos por e-mail")).toBeChecked(),
    );
    expect(listarPreferenciasNotificacao).toHaveBeenCalledWith("tkn");
    expect(screen.getByLabelText("Severidade mínima")).toHaveValue(
      "EMERGENCIA",
    );
    expect(screen.getByLabelText("Severidade mínima")).toBeEnabled();
    expect(screen.queryByText("Carregando preferências…")).toBeNull();
  });

  it("usa a preferência padrão sem canal de e-mail e bloqueia a severidade", async () => {
    listarPreferenciasNotificacao.mockResolvedValue([]);
    renderSettings();
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Salvar preferências" }),
      ).toBeEnabled(),
    );
    expect(screen.getByLabelText("Ativar avisos por e-mail")).not.toBeChecked();
    expect(screen.getByLabelText("Severidade mínima")).toHaveValue("ALERTA");
    expect(screen.getByLabelText("Severidade mínima")).toBeDisabled();
  });

  it("bloqueia o salvamento após falha de carga e permite tentar novamente", async () => {
    listarPreferenciasNotificacao
      .mockRejectedValueOnce(new Error("offline"))
      .mockResolvedValueOnce([ativa]);
    renderSettings();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível carregar suas preferências de aviso.",
    );

    const saveButton = screen.getByRole("button", {
      name: "Salvar preferências",
    });
    expect(saveButton).toBeDisabled();
    expect(screen.getByLabelText("Ativar avisos por e-mail")).toBeDisabled();
    fireEvent.submit(saveButton.closest("form"));
    expect(salvarPreferenciaNotificacao).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Tentar novamente" }));
    await waitFor(() =>
      expect(screen.getByLabelText("Ativar avisos por e-mail")).toBeChecked(),
    );
    expect(listarPreferenciasNotificacao).toHaveBeenCalledTimes(2);
    expect(
      screen.getByRole("button", { name: "Salvar preferências" }),
    ).toBeEnabled();
  });

  it("ativa, escolhe a severidade e salva na conta", async () => {
    listarPreferenciasNotificacao.mockResolvedValue([]);
    let concluir;
    salvarPreferenciaNotificacao.mockReturnValue(
      new Promise((resolve) => {
        concluir = resolve;
      }),
    );
    renderSettings();
    await waitFor(() =>
      expect(screen.getByLabelText("Ativar avisos por e-mail")).toBeEnabled(),
    );

    fireEvent.click(screen.getByLabelText("Ativar avisos por e-mail"));
    fireEvent.change(screen.getByLabelText("Severidade mínima"), {
      target: { value: "ATENCAO" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Salvar preferências" }),
    );

    expect(
      await screen.findByRole("button", { name: "Salvando…" }),
    ).toBeDisabled();
    expect(salvarPreferenciaNotificacao).toHaveBeenCalledWith("tkn", "EMAIL", {
      ativa: true,
      severidade_minima: "ATENCAO",
    });
    concluir({ canal: "EMAIL", ativa: true, severidade_minima: "ATENCAO" });
    expect(
      await screen.findByText("Sua preferência de avisos foi salva na conta."),
    ).toBeInTheDocument();
  });

  it("mostra erro quando não consegue salvar", async () => {
    listarPreferenciasNotificacao.mockResolvedValue([ativa]);
    salvarPreferenciaNotificacao.mockRejectedValue(new Error("500"));
    renderSettings();
    await waitFor(() =>
      expect(screen.getByLabelText("Ativar avisos por e-mail")).toBeChecked(),
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Salvar preferências" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível salvar.",
    );
    expect(
      screen.getByRole("button", { name: "Salvar preferências" }),
    ).toBeEnabled();
  });

  it("ignora a resposta que chega depois de desmontar", async () => {
    let responder;
    listarPreferenciasNotificacao.mockReturnValue(
      new Promise((resolve) => {
        responder = resolve;
      }),
    );
    const { unmount } = renderSettings();
    unmount();
    responder([ativa]);
    await Promise.resolve();
    expect(listarPreferenciasNotificacao).toHaveBeenCalledOnce();
  });
});
