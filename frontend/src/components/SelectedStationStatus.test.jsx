import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import SelectedStationStatus from "./SelectedStationStatus";

const listarMedicoesEstacao = vi.fn();

vi.mock("../api/cliente", () => ({
  listarMedicoesEstacao: (...args) => listarMedicoesEstacao(...args),
}));

const station = {
  codigo: 123,
  nome: "Rio Exemplo",
  municipio: "Cidade",
  uf: "SP",
  rio: "Rio Azul",
  severidade: "ALERTA",
  severidade_rotulo: "Alerta",
  grandezas: ["CHUVA", "NIVEL"],
  alerta: { mensagem: "Nível acima da cota de atenção." },
};

function series(medicoes) {
  return { medicoes };
}

describe("SelectedStationStatus", () => {
  beforeEach(() => listarMedicoesEstacao.mockReset());

  it("pede seleção quando não há estação", () => {
    render(<SelectedStationStatus station={null} />);
    expect(screen.getByText(/Selecione uma estação/)).toBeInTheDocument();
  });

  it("exibe alerta, chuva acumulada e nível convertido para metros", async () => {
    listarMedicoesEstacao
      .mockResolvedValueOnce(
        series([
          { valor: 1.5, data_hora_utc: "2026-01-01T00:00:00Z" },
          { valor: 2.5, data_hora_utc: "2026-01-01T01:00:00Z" },
        ]),
      )
      .mockResolvedValueOnce(
        series([
          { valor: 300, data_hora_utc: "2026-01-01T00:00:00Z" },
          { valor: 350, data_hora_utc: "2026-01-01T01:00:00Z" },
        ]),
      );
    render(<SelectedStationStatus station={station} />);

    expect(await screen.findByText("4 mm")).toBeInTheDocument();
    expect(screen.getByText("3,5 m")).toBeInTheDocument();
    expect(screen.getByText(/Variação: \+50 cm em 6h/)).toBeInTheDocument();
    expect(screen.getByText(station.alerta.mensagem)).toBeInTheDocument();
    expect(listarMedicoesEstacao).toHaveBeenCalledTimes(2);
  });

  it("informa grandezas não medidas e falhas individuais", async () => {
    listarMedicoesEstacao.mockRejectedValue(new Error("indisponível"));
    const chuvaOnly = { ...station, grandezas: ["CHUVA"], alerta: null };
    const { rerender } = render(<SelectedStationStatus station={chuvaOnly} />);
    expect(await screen.findAllByText("Medição indisponível")).toHaveLength(1);
    expect(screen.getByText(/não mede nível do rio/)).toBeInTheDocument();

    listarMedicoesEstacao.mockReset();
    listarMedicoesEstacao.mockResolvedValue({ medicoes: [] });
    rerender(<SelectedStationStatus station={station} />);
    expect(await screen.findAllByText("Sem leitura recente")).toHaveLength(2);
  });

  it("mostra erro geral se falhar a preparação dos dados da estação", async () => {
    const invalidStation = { ...station };
    Object.defineProperty(invalidStation, "grandezas", {
      get() {
        throw new Error("grandezas indisponíveis");
      },
    });
    render(<SelectedStationStatus station={invalidStation} />);
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Não foi possível carregar as medições recentes",
    );
  });

  it("distingue estação sem leituras integradas, sem pedir medições", () => {
    const cemaden = {
      ...station,
      severidade: "NORMAL",
      severidade_rotulo: "Normal",
      grandezas: ["CHUVA"],
      alerta: null,
      provedor_leituras: "CEMADEN",
      leituras_integradas: false,
    };
    render(<SelectedStationStatus station={cemaden} />);

    expect(listarMedicoesEstacao).not.toHaveBeenCalled();
    expect(screen.getByText("Sem leituras")).toBeInTheDocument();
    expect(screen.queryByText("Normal")).not.toBeInTheDocument();
    expect(
      screen.getByText("Leituras ainda não integradas"),
    ).toBeInTheDocument();
    expect(screen.getByText(/não mede nível do rio/)).toBeInTheDocument();
    expect(screen.getByText(/publicadas pelo Cemaden/)).toBeInTheDocument();
    expect(screen.queryByText("Sem leitura recente")).not.toBeInTheDocument();
  });

  it("mostra a fonte junto do horário da leitura", async () => {
    listarMedicoesEstacao.mockResolvedValue(
      series([{ valor: 300, data_hora_utc: "2026-01-01T01:00:00Z" }]),
    );
    render(
      <SelectedStationStatus
        station={{
          ...station,
          provedor_leituras: "ANA",
          leituras_integradas: true,
        }}
      />,
    );

    expect(await screen.findAllByText(/Medido .* · ANA/)).toHaveLength(2);
  });
});
