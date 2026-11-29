import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ActiveAlertsCard from "./ActiveAlertsCard";

const listarAlertasAtivos = vi.fn();

vi.mock("../api/cliente", () => ({
  listarAlertasAtivos: (...args) => listarAlertasAtivos(...args),
}));

function renderCard() {
  return render(
    <MemoryRouter>
      <ActiveAlertsCard />
    </MemoryRouter>,
  );
}

describe("ActiveAlertsCard", () => {
  beforeEach(() => listarAlertasAtivos.mockReset());

  it("mostra carregamento e ordena alertas por severidade", async () => {
    let resolveAlerts;
    listarAlertasAtivos.mockReturnValue(
      new Promise((resolve) => {
        resolveAlerts = resolve;
      }),
    );
    renderCard();
    expect(screen.getByText(/Consultando alertas/)).toBeInTheDocument();

    resolveAlerts([
      {
        id: "normal",
        codigo_estacao: 1,
        severidade: "NORMAL",
        severidade_rotulo: "Normal",
        mensagem: "Tudo normal",
        emitido_em: "2026-01-01T00:00:00Z",
      },
      {
        id: "alerta",
        codigo_estacao: 2,
        severidade: "ALERTA",
        severidade_rotulo: "Alerta",
        mensagem: "Rio subindo",
        emitido_em: "2026-01-01T00:00:00Z",
      },
    ]);

    const links = await screen.findAllByRole("link");
    expect(links[0]).toHaveAttribute("href", "/estacoes/2");
    expect(screen.getByText("2 alertas")).toBeInTheDocument();
  });

  it("mostra lista vazia e detalhes do erro", async () => {
    listarAlertasAtivos.mockResolvedValueOnce([]);
    const { unmount } = renderCard();
    expect(
      await screen.findByText(/Nenhum alerta ativo nas esta/),
    ).toBeInTheDocument();
    unmount();

    listarAlertasAtivos.mockRejectedValueOnce(new Error("API indisponível"));
    renderCard();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "API indisponível",
    );
  });

  it("limita a cinco alertas e exibe a quantidade restante", async () => {
    listarAlertasAtivos.mockResolvedValueOnce(
      Array.from({ length: 7 }, (_, index) => ({
        id: `alert-${index}`,
        codigo_estacao: index + 1,
        severidade: "NORMAL",
        severidade_rotulo: "Normal",
        mensagem: `Mensagem ${index}`,
        emitido_em: `2026-01-0${index + 1}T00:00:00Z`,
      })),
    );
    renderCard();
    await waitFor(() => expect(screen.getAllByRole("link")).toHaveLength(5));
    expect(screen.getByText("E mais 2 alertas.")).toBeInTheDocument();
  });
});
