import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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
    await waitFor(() =>
      expect(
        screen.getByText(/Não foi possível confirmar a origem/),
      ).toBeInTheDocument(),
    );
  });
});
