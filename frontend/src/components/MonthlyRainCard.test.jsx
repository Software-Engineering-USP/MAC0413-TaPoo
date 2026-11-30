import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import MonthlyRainCard from "./MonthlyRainCard";

const obterChuvaMensal = vi.fn();

vi.mock("../api/cliente", () => ({
  obterChuvaMensal: (...args) => obterChuvaMensal(...args),
}));

const reference = {
  nome: "Estação de referência",
  uf: "SP",
  distancia_km: 3.2,
};

describe("MonthlyRainCard", () => {
  beforeEach(() => obterChuvaMensal.mockReset());

  it("mostra carregamento e comparação da chuva", async () => {
    obterChuvaMensal.mockResolvedValue({
      ano: 2026,
      mes: 2,
      classificacao: "ACIMA",
      classificacao_rotulo: "Acima do normal",
      acumulado_mm: 182.4,
      normal_mm: 141.2,
      percentual: 129.2,
      atualizado: true,
      medicoes: 12,
      referencia: reference,
    });
    render(<MonthlyRainCard codigo={123} />);
    expect(screen.getByText("Calculando chuva do mês...")).toBeInTheDocument();
    expect(await screen.findByText("Acima do normal")).toBeInTheDocument();
    expect(screen.getByText(/182,4 mm/)).toBeInTheDocument();
    expect(screen.getByText(/129% da normal/)).toBeInTheDocument();
  });

  it("explica ausência de leituras sem classificar como abaixo do normal", async () => {
    obterChuvaMensal.mockResolvedValue({
      ano: 2026,
      mes: 1,
      classificacao: "SEM_DADOS",
      atualizado: true,
      normal_mm: 120,
      referencia: reference,
    });
    render(<MonthlyRainCard codigo={123} />);
    expect(
      await screen.findByText(/não retornou leituras de chuva/),
    ).toBeInTheDocument();
    expect(screen.queryByText("Abaixo do normal")).not.toBeInTheDocument();
  });

  it("separa fonte indisponível sem dados salvos e erros HTTP", async () => {
    obterChuvaMensal.mockResolvedValueOnce({
      ano: 2026,
      mes: 1,
      classificacao: "SEM_DADOS",
      atualizado: false,
      normal_mm: 120,
      referencia: reference,
    });
    const { unmount } = render(<MonthlyRainCard codigo={1} />);
    expect(
      await screen.findByText(/fonte está indisponível/),
    ).toBeInTheDocument();
    unmount();

    obterChuvaMensal.mockResolvedValueOnce({
      ano: 2026,
      mes: 1,
      classificacao: "NORMAL",
      classificacao_rotulo: "Normal",
      acumulado_mm: 120,
      normal_mm: 120,
      percentual: null,
      atualizado: false,
      medicoes: 1,
      referencia: reference,
    });
    render(<MonthlyRainCard codigo={2} />);
    expect(await screen.findByText(/Fonte indisponível/)).toBeInTheDocument();
    expect(screen.getByText("120 mm")).toBeInTheDocument();
  });

  it("informa erro ao consultar a API", async () => {
    obterChuvaMensal.mockImplementationOnce(() =>
      Promise.resolve().then(() => {
        throw new Error("serviço indisponível");
      }),
    );
    render(<MonthlyRainCard codigo={123} />);
    expect(await screen.findByText(/serviço indisponível/)).toBeInTheDocument();
  });
});
