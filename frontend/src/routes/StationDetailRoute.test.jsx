import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import StationDetailRoute from "./StationDetailRoute";

const { useParams, useOutletContext } = vi.hoisted(() => ({
  useParams: vi.fn(() => ({ codigo: "123" })),
  useOutletContext: vi.fn(() => ({ onCloseInfoSheet: vi.fn() })),
}));
const api = vi.hoisted(() => ({
  obterEstacao: vi.fn(),
  obterLimitesEstacao: vi.fn(),
  listarMedicoesEstacao: vi.fn(),
  obterMetadados: vi.fn(),
}));

vi.mock("react-router", () => ({ useParams, useOutletContext }));
vi.mock("../api/cliente", () => ({ ...api, usaApiReal: true }));
vi.mock("../components/MonthlyRainCard", () => ({
  default: ({ codigo }) => <div>Chuva mensal da estação {codigo}</div>,
}));

const station = {
  codigo: 123,
  nome: "Rio de Teste",
  municipio: "São Paulo",
  uf: "SP",
  rio: "Tietê",
  tipo: "FLUVIOMETRICA",
  severidade: "ALERTA",
  severidade_rotulo: "Alerta",
  grandezas: ["NIVEL", "CHUVA"],
  alerta: {
    mensagem: "Nível acima da cota de atenção.",
    emitido_em: "2026-01-01T12:00:00Z",
    fatores: [{ descricao: "Subida rápida" }],
  },
};

function setup() {
  return render(<StationDetailRoute />);
}

describe("StationDetailRoute", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useParams.mockReturnValue({ codigo: "123" });
    useOutletContext.mockReturnValue({ onCloseInfoSheet: vi.fn() });
    api.obterEstacao.mockResolvedValue(station);
    api.obterLimitesEstacao.mockResolvedValue([
      {
        grandeza: "NIVEL",
        tipo: "COTA",
        descricao: "Cotas do rio",
        unidade: "cm",
        atencao: 300,
        alerta: 400,
        emergencia: 500,
      },
    ]);
    api.obterMetadados.mockResolvedValue({ origem_dados: "real" });
    api.listarMedicoesEstacao.mockResolvedValue({
      grandeza_rotulo: "Nível",
      unidade: "cm",
      medicoes: [
        {
          valor: 310,
          data_hora_utc: "2026-01-01T10:00:00Z",
          consistencia: "CONSISTIDO",
          origem: "ANA",
          status_fonte: "OK",
        },
        {
          valor: 420,
          data_hora_utc: "2026-01-01T11:00:00Z",
          atualizado_na_fonte_em: "2026-01-01T11:05:00Z",
          consistencia: "BRUTO",
        },
      ],
    });
  });

  it("mostra carregamento e erro ao não encontrar a estação", async () => {
    api.obterEstacao.mockRejectedValueOnce(new Error("Estação não encontrada"));
    const closeSheet = vi.fn();
    useOutletContext.mockReturnValue({ onCloseInfoSheet: closeSheet });
    setup();
    expect(
      screen.getByText("Carregando dados da estação..."),
    ).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Estação não encontrada",
    );
    fireEvent.click(screen.getByRole("button", { name: /Voltar/ }));
    expect(closeSheet).toHaveBeenCalled();
  });

  it("apresenta dados, alerta, gráfico, limites e filtros de período/grandeza", async () => {
    setup();
    expect(
      await screen.findByRole("heading", { name: "Rio de Teste" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Nível acima da cota de atenção."),
    ).toBeInTheDocument();
    expect(screen.getByText("Subida rápida")).toBeInTheDocument();
    await waitFor(() => expect(api.listarMedicoesEstacao).toHaveBeenCalled());
    expect(document.querySelector(".station-chart-wrap")).toBeInTheDocument();
    expect(screen.getByText("420 cm")).toBeInTheDocument();
    expect(screen.getByText("Cotas do rio")).toBeInTheDocument();
    expect(
      screen.getByText(/A ANA fornece medições, não estas cotas/),
    ).toBeInTheDocument();
    expect(screen.getByText("Chuva mensal da estação 123")).toBeInTheDocument();
    expect(screen.getByText(/Dados reais/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Período"), {
      target: { value: "168" },
    });
    await waitFor(() =>
      expect(api.listarMedicoesEstacao).toHaveBeenLastCalledWith(
        "123",
        expect.objectContaining({ grandeza: "NIVEL" }),
      ),
    );
    fireEvent.change(screen.getByLabelText("Grandeza"), {
      target: { value: "CHUVA" },
    });
    await waitFor(() =>
      expect(api.listarMedicoesEstacao).toHaveBeenLastCalledWith(
        "123",
        expect.objectContaining({ grandeza: "CHUVA" }),
      ),
    );
  });

  it("trata limites indisponíveis, erro nas medições e estação sem dados", async () => {
    api.obterLimitesEstacao.mockRejectedValueOnce(
      new Error("limites indisponíveis"),
    );
    api.listarMedicoesEstacao.mockRejectedValueOnce(
      new Error("medição indisponível"),
    );
    const { unmount: unmountFirst } = setup();
    expect(await screen.findByText("medição indisponível")).toBeInTheDocument();
    expect(
      screen.getByText("Não foi possível carregar os limites desta estação."),
    ).toBeInTheDocument();
    unmountFirst();

    api.obterEstacao.mockResolvedValueOnce({
      ...station,
      grandezas: [],
      alerta: null,
      tipo: "PLUVIOMETRICA",
      severidade: "DESCONHECIDA",
    });
    api.obterLimitesEstacao.mockResolvedValueOnce([]);
    api.listarMedicoesEstacao.mockClear();
    const { unmount } = setup();
    expect(
      await screen.findByText("Nenhuma medição ou regra disponível."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Nenhum alerta ativo para esta estação."),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("Chuva mensal da estação 123"),
    ).not.toBeInTheDocument();
    unmount();
  });

  it("renderiza série vazia, limites ausentes e origem simulada", async () => {
    api.obterEstacao.mockResolvedValueOnce({
      ...station,
      alerta: null,
      grandezas: ["VAZAO"],
    });
    api.obterLimitesEstacao.mockResolvedValueOnce([]);
    api.obterMetadados.mockResolvedValue({ origem_dados: "simulado" });
    api.listarMedicoesEstacao.mockResolvedValueOnce({
      grandeza_rotulo: "Vazão",
      unidade: "m³/s",
      medicoes: [],
    });
    setup();
    expect(
      await screen.findByText("Não há medições neste período."),
    ).toBeInTheDocument();
    expect(screen.getByText(/não há limites cadastrados/i)).toBeInTheDocument();
    expect(screen.getAllByText(/dados simulados/i)).toHaveLength(2);
    expect(screen.getByText(/demonstração/i)).toBeInTheDocument();
  });

  it("explica a estação sem leituras integradas e não pede medições", async () => {
    api.obterEstacao.mockResolvedValue({
      ...station,
      tipo: "PLUVIOMETRICA",
      severidade: "NORMAL",
      severidade_rotulo: "Normal",
      grandezas: ["CHUVA"],
      alerta: null,
      provedor_leituras: "CEMADEN",
      leituras_integradas: false,
    });
    api.obterLimitesEstacao.mockResolvedValue([]);
    setup();

    expect(await screen.findByText("Sem leituras")).toBeInTheDocument();
    expect(screen.getByText(/leituras: Cemaden/)).toHaveTextContent(
      "última atualização: leituras ainda não integradas",
    );
    expect(
      screen.getByText(/não é possível avaliar a situação/),
    ).toBeInTheDocument();
    expect(screen.getByText(/publicadas pelo Cemaden/)).toBeInTheDocument();
    expect(
      screen.queryByText(/Chuva mensal da estação/),
    ).not.toBeInTheDocument();
    expect(api.listarMedicoesEstacao).not.toHaveBeenCalled();
    expect(screen.queryByText("Período")).not.toBeInTheDocument();
  });
});
