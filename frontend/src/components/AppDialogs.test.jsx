import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AboutDialog, ConfirmDialog, SavePlaceDialog } from "./AppDialogs";

const obterMetadados = vi.fn();

vi.mock("../api/cliente", () => ({
  obterMetadados: (...args) => obterMetadados(...args),
  usaApiReal: true,
}));

describe("diálogos da aplicação", () => {
  beforeEach(() => obterMetadados.mockReset());

  it("não renderiza diálogos fechados e foca o campo ao abrir", () => {
    const { rerender } = render(
      <SavePlaceDialog
        open={false}
        name=""
        onNameChange={vi.fn()}
        onSubmit={vi.fn()}
        onClose={vi.fn()}
      />,
    );
    expect(screen.queryByText("Nome para este local")).not.toBeInTheDocument();
    rerender(
      <SavePlaceDialog
        open
        name="Casa"
        onNameChange={vi.fn()}
        onSubmit={vi.fn()}
        onClose={vi.fn()}
      />,
    );
    expect(screen.getByPlaceholderText("Ex: Minha Casa")).toHaveFocus();
  });

  it("envia ou cancela o diálogo de local salvo", () => {
    const onSubmit = vi.fn((event) => event.preventDefault());
    const onNameChange = vi.fn();
    const onClose = vi.fn();
    render(
      <SavePlaceDialog
        open
        name="Casa"
        onNameChange={onNameChange}
        onSubmit={onSubmit}
        onClose={onClose}
      />,
    );
    fireEvent.change(screen.getByPlaceholderText("Ex: Minha Casa"), {
      target: { value: "Trabalho" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancelar" }));
    expect(onNameChange).toHaveBeenCalledWith("Trabalho");
    expect(onSubmit).toHaveBeenCalled();
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("confirma ou cancela remoção", () => {
    const onConfirm = vi.fn();
    const onClose = vi.fn();
    const { rerender } = render(
      <ConfirmDialog
        open
        message="Remover Casa?"
        onConfirm={onConfirm}
        onClose={onClose}
      />,
    );
    expect(screen.getByRole("alertdialog")).toHaveAttribute(
      "aria-modal",
      "true",
    );
    fireEvent.click(screen.getByRole("button", { name: "Remover" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancelar" }));
    expect(onConfirm).toHaveBeenCalledOnce();
    expect(onClose).toHaveBeenCalledOnce();
    rerender(
      <ConfirmDialog
        open={false}
        message="Remover Casa?"
        onConfirm={onConfirm}
        onClose={onClose}
      />,
    );
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("exibe a origem dos dados e trata falha de metadados", async () => {
    obterMetadados.mockResolvedValue({ origem_dados: "real" });
    const onClose = vi.fn();
    const { unmount } = render(<AboutDialog open onClose={onClose} />);
    expect(screen.getByText(/Consultando a origem/)).toBeInTheDocument();
    expect(await screen.findByText("Dados reais da ANA.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
    expect(onClose).toHaveBeenCalledOnce();
    unmount();

    obterMetadados.mockImplementationOnce(() =>
      Promise.resolve().then(() => {
        throw new Error("offline");
      }),
    );
    render(<AboutDialog open onClose={vi.fn()} />);
    expect(
      await screen.findByText(/Não foi possível confirmar a origem/),
    ).toBeInTheDocument();
  });

  it("não consulta metadados quando AboutDialog está fechado e cancela ao desmontar", async () => {
    const { rerender, unmount } = render(
      <AboutDialog open={false} onClose={vi.fn()} />,
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(obterMetadados).not.toHaveBeenCalled();

    let resolveMetadados;
    obterMetadados.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveMetadados = resolve;
        }),
    );
    rerender(<AboutDialog open onClose={vi.fn()} />);
    expect(obterMetadados).toHaveBeenCalledOnce();
    unmount();
    resolveMetadados({ origem_dados: "simulado" });
    await Promise.resolve();
  });
});

describe("SavePlaceDialog com raio e edição", () => {
  it("escolhe o raio, mostra o destino e o estado de envio", () => {
    const onRadiusChange = vi.fn();
    const { rerender } = render(
      <SavePlaceDialog
        open
        name="Casa"
        onNameChange={vi.fn()}
        radiusKm={5}
        onRadiusChange={onRadiusChange}
        onSubmit={vi.fn()}
        onClose={vi.fn()}
      />,
    );
    expect(screen.getByLabelText(/Raio de acompanhamento/)).toHaveValue("5");
    fireEvent.change(screen.getByLabelText(/Raio de acompanhamento/), {
      target: { value: "20" },
    });
    expect(onRadiusChange).toHaveBeenCalledWith(20);
    expect(screen.getByText(/Fica salvo neste navegador/)).toBeInTheDocument();

    rerender(
      <SavePlaceDialog
        open
        mode="editar"
        name="Casa"
        onNameChange={vi.fn()}
        radiusKm={20}
        onRadiusChange={onRadiusChange}
        isSaving
        error="Sem conexão com o servidor"
        destination="conta"
        onSubmit={vi.fn()}
        onClose={vi.fn()}
      />,
    );
    expect(
      screen.getByRole("heading", { name: "Editar local salvo" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Salvando…" })).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent("Sem conexão");
    expect(screen.getByText(/Fica salvo na sua conta/)).toBeInTheDocument();
  });

  it("no modo de edição o botão diz que salva as alterações", () => {
    render(
      <SavePlaceDialog
        open
        mode="editar"
        name="Casa"
        onNameChange={vi.fn()}
        onRadiusChange={vi.fn()}
        onSubmit={vi.fn()}
        onClose={vi.fn()}
      />,
    );
    expect(
      screen.getByRole("button", { name: "Salvar alterações" }),
    ).toBeEnabled();
  });
});
