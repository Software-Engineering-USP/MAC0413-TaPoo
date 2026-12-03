import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useOutletContext, useParams } from "react-router";
import {
  obterEstacao,
  obterLimitesEstacao,
  listarMedicoesEstacao,
  obterMetadados,
  usaApiReal,
} from "../api/cliente";
import CivilDefenseWarning from "../components/CivilDefenseWarning";
import MonthlyRainCard from "../components/MonthlyRainCard";
import {
  MENSAGEM_SEM_LEITURAS,
  explicarSemLeituras,
  leiturasIntegradas,
  nomeProvedor,
} from "../leituras";

const granularityLabels = { CHUVA: "Chuva", NIVEL: "Nível", VAZAO: "Vazão" };
const severityClasses = {
  NORMAL: "station-detail-severity-normal",
  ATENCAO: "station-detail-severity-attention",
  ALERTA: "station-detail-severity-alert",
  EMERGENCIA: "station-detail-severity-emergency",
};

function formatDate(value) {
  if (!value) return "Horário indisponível";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Horário indisponível";
  return new Intl.DateTimeFormat("pt-BR", {
    dateStyle: "short",
    timeStyle: "short",
    timeZone: "America/Sao_Paulo",
  }).format(date);
}

function formatChartDateTime(value) {
  if (!value) return "Horário indisponível";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Horário indisponível";
  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "America/Sao_Paulo",
  }).format(date);
}

function formatValue(value, unit) {
  return `${new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 }).format(value)} ${unit}`;
}

function useChartWidth(enabled) {
  const chartWrapRef = useRef(null);
  const [chartWidth, setChartWidth] = useState(480);
  useLayoutEffect(() => {
    if (!enabled) return undefined;
    const element = chartWrapRef.current;
    if (!element) return undefined;

    const measure = (entry) => {
      const measuredWidth = entry?.contentRect?.width;
      const width = Math.round(
        measuredWidth || element.getBoundingClientRect().width,
      );
      if (width > 0) setChartWidth(width);
    };
    measure();

    if (typeof ResizeObserver === "undefined") {
      window.addEventListener("resize", measure);
      return () => window.removeEventListener("resize", measure);
    }

    const observer = new ResizeObserver(([entry]) => measure(entry));
    observer.observe(element);
    return () => observer.disconnect();
  }, [enabled]);
  return [chartWrapRef, chartWidth];
}

function orderMeasurements(measurements) {
  const points = [...measurements];
  const allDatesValid = points.every((item) =>
    Number.isFinite(Date.parse(item.data_hora_utc)),
  );
  if (allDatesValid) {
    points.sort(
      (left, right) =>
        Date.parse(left.data_hora_utc) - Date.parse(right.data_hora_utc),
    );
  }
  return { points, allDatesValid };
}

function createChartBounds(chartWidth) {
  return {
    left: 82,
    right: Math.max(chartWidth - 12, 83),
    top: 16,
    bottom: 130,
  };
}

function createXAxisPosition(item, index, points, chart, timeRange) {
  if (points.length === 1) return (chart.left + chart.right) / 2;
  const proportion = timeRange.valid
    ? (Date.parse(item.data_hora_utc) - timeRange.start) /
      (timeRange.end - timeRange.start)
    : index / (points.length - 1);
  return chart.left + proportion * (chart.right - chart.left);
}

function createYAxisPosition(value, minimum, span, chart) {
  return chart.bottom - ((value - minimum) / span) * (chart.bottom - chart.top);
}

function createChartScale(points, allDatesValid, chart, limite) {
  const values = points.map((item) => item.valor);
  const thresholdValues = [
    limite?.atencao,
    limite?.alerta,
    limite?.emergencia,
  ].filter((value) => value != null);
  const maximum = Math.max(...values, ...thresholdValues, 0);
  const minimum = Math.min(...values, 0);
  const span = Math.max(maximum - minimum, 1);
  const timestamps = points.map((item) => Date.parse(item.data_hora_utc));
  const timeRange = {
    start: timestamps[0],
    end: timestamps.at(-1),
    valid: allDatesValid && timestamps.at(-1) > timestamps[0],
  };
  const xFor = (item, index) =>
    createXAxisPosition(item, index, points, chart, timeRange);
  const yFor = (value) => createYAxisPosition(value, minimum, span, chart);
  const coordinates = points.map(
    (item, index) => `${xFor(item, index)},${yFor(item.valor)}`,
  );
  return {
    timestamps,
    timeRange,
    xFor,
    yFor,
    coordinates,
    valueTicks: [minimum, minimum + span / 2, minimum + span],
  };
}

function selectTimeTickIndices(points, timestamps, timeRange, chart, xFor) {
  const lastIndex = points.length - 1;
  const endpoints = [...new Set([0, lastIndex])];
  if (chart.right - chart.left < 160) return [lastIndex];
  if (points.length <= 2) return endpoints;
  const midpoint = timeRange.valid
    ? timeRange.start + (timeRange.end - timeRange.start) / 2
    : lastIndex / 2;
  let middleIndex = -1;
  let closestDistance = Number.POSITIVE_INFINITY;
  for (let index = 1; index < lastIndex; index += 1) {
    const position = timeRange.valid ? timestamps[index] : index;
    const distance = Math.abs(position - midpoint);
    if (distance < closestDistance) {
      closestDistance = distance;
      middleIndex = index;
    }
  }
  const middleX = xFor(points[middleIndex], middleIndex);
  if (middleX - chart.left < 100 || chart.right - middleX < 100) {
    return endpoints;
  }
  return [0, middleIndex, lastIndex];
}

function describeChartTime(allDatesValid, timeRange) {
  if (!allDatesValid) {
    return "Leituras com data inválida são mostradas na ordem recebida, sem horário no eixo.";
  }
  if (!timeRange.valid) {
    return "Horários no fuso de Brasília; não há intervalo válido para comparar as medições.";
  }
  return "Horários no fuso de Brasília; os intervalos entre leituras são proporcionais ao tempo decorrido.";
}

function createThresholdLines(limite, yFor) {
  if (!limite) return [];
  return (
    [
      ["Atenção", limite.atencao, "attention"],
      ["Alerta", limite.alerta, "alert"],
      ["Emergência", limite.emergencia, "emergency"],
    ]
      // Sem cota de inundação publicada, o limite de emergência vem null.
      .filter(([, value]) => value != null)
      .map(([label, value, level]) => ({
        label,
        level,
        y: yFor(value),
      }))
  );
}

function timeLabelAnchor(index, lastIndex) {
  if (lastIndex === 0) return "middle";
  if (index === 0) return "start";
  if (index === lastIndex) return "end";
  return "middle";
}

function MeasurementChart({ serie, limite }) {
  const { points, allDatesValid } = orderMeasurements(serie.medicoes);
  const [chartWrapRef, chartWidth] = useChartWidth(points.length > 0);
  if (!points.length) {
    return (
      <p className="station-detail-empty">Não há medições neste período.</p>
    );
  }

  const chart = createChartBounds(chartWidth);
  const scale = createChartScale(points, allDatesValid, chart, limite);
  const timeTickIndices = selectTimeTickIndices(
    points,
    scale.timestamps,
    scale.timeRange,
    chart,
    scale.xFor,
  );
  const timeNote = describeChartTime(allDatesValid, scale.timeRange);
  const thresholdLines = createThresholdLines(limite, scale.yFor);
  const latest = points.at(-1);

  return (
    <>
      <div
        ref={chartWrapRef}
        className="station-chart-wrap"
        role="img"
        aria-label={`Gráfico de ${serie.grandeza_rotulo}. ${timeNote} Eixo vertical: valores em ${serie.unidade}.`}
      >
        <svg
          viewBox={`0 0 ${chartWidth} 170`}
          preserveAspectRatio="xMinYMin meet"
          aria-hidden="true"
        >
          {scale.valueTicks.map((value) => {
            const y = scale.yFor(value);
            return (
              <g key={value}>
                <line
                  x1={chart.left}
                  x2={chart.right}
                  y1={y}
                  y2={y}
                  className="station-chart-grid"
                />
                <text
                  x={chart.left - 7}
                  y={y + 4}
                  textAnchor="end"
                  className="station-chart-axis-label"
                >
                  {new Intl.NumberFormat("pt-BR", {
                    maximumFractionDigits: 2,
                  }).format(value)}
                </text>
              </g>
            );
          })}
          <text
            x="13"
            y={(chart.top + chart.bottom) / 2}
            textAnchor="middle"
            transform={`rotate(-90 13 ${(chart.top + chart.bottom) / 2})`}
            className="station-chart-axis-label"
          >
            {serie.unidade}
          </text>
          {thresholdLines.map((line) => (
            <line
              key={line.label}
              x1={chart.left}
              x2={chart.right}
              y1={line.y}
              y2={line.y}
              className={`station-chart-threshold station-chart-threshold-${line.level}`}
            />
          ))}
          <line
            x1={chart.left}
            x2={chart.right}
            y1={chart.bottom}
            y2={chart.bottom}
            className="station-chart-axis"
          />
          <polyline
            points={scale.coordinates.join(" ")}
            className="station-chart-line"
          />
          {timeTickIndices.map((index) => {
            const item = points[index];
            return (
              <text
                key={`${item.data_hora_utc}-${index}`}
                x={scale.xFor(item, index)}
                y={chart.bottom + 23}
                textAnchor={timeLabelAnchor(index, points.length - 1)}
                className="station-chart-axis-label"
              >
                {formatChartDateTime(item.data_hora_utc)}
              </text>
            );
          })}
        </svg>
      </div>
      <div className="station-chart-caption">
        <span>
          Última leitura:{" "}
          <strong>{formatValue(latest.valor, serie.unidade)}</strong>
        </span>
        <span>{formatDate(latest.data_hora_utc)}</span>
      </div>
      {thresholdLines.length > 0 && (
        <div
          className="station-chart-legend"
          aria-label="Limites exibidos no gráfico"
        >
          {thresholdLines.map((line) => (
            <span key={line.label}>
              <i
                className={`station-chart-dot station-chart-dot-${line.level}`}
              />
              {line.label}
            </span>
          ))}
        </div>
      )}
      <p className="station-detail-muted">{timeNote}</p>
      {latest.atualizado_na_fonte_em && (
        <p className="station-detail-muted">
          Atualização informada pela fonte:{" "}
          {formatDate(latest.atualizado_na_fonte_em)}
        </p>
      )}
    </>
  );
}

function LimitCards({ limites, grandeza, indisponiveis }) {
  const limitesDaGrandeza = limites.filter(
    (item) => item.grandeza === grandeza,
  );
  if (!limitesDaGrandeza.length) {
    return (
      <p className="station-detail-empty">
        {indisponiveis ? (
          "Não foi possível carregar os limites desta estação."
        ) : (
          <>
            Não há limites cadastrados para{" "}
            {granularityLabels[grandeza]?.toLocaleLowerCase("pt-BR") ||
              "esta medição"}{" "}
            nesta estação. A severidade não pode ser calculada por uma cota não
            cadastrada.
          </>
        )}
      </p>
    );
  }

  return limitesDaGrandeza.map((limite) => (
    <div key={limite.tipo}>
      <p className="station-detail-muted">
        {limite.descricao}
        {limite.janela_horas ? ` · acumulado em ${limite.janela_horas} h` : ""}
      </p>
      <div className="station-limit-grid">
        {[
          ["Atenção", limite.atencao],
          ["Alerta", limite.alerta],
          ["Emergência", limite.emergencia],
        ]
          .filter(([, value]) => value != null)
          .map(([label, value]) => (
            <div className="station-limit-item" key={`${limite.tipo}-${label}`}>
              <span>{label}</span>
              <strong>{formatValue(value, limite.unidade)}</strong>
            </div>
          ))}
      </div>
    </div>
  ));
}

function chooseGranularity(current, granularities) {
  if (current && granularities.includes(current)) return current;
  if (granularities.includes("NIVEL")) return "NIVEL";
  return granularities[0] || null;
}

function stationTypeLabel(station) {
  return station.tipo === "FLUVIOMETRICA" ? "Fluviométrica" : "Pluviométrica";
}

function dataOriginLabel(metadados) {
  if (metadados?.origem_dados === "simulado") return "Dados simulados";
  if (metadados?.origem_dados === "real") return "Dados reais";
  return "Origem não informada";
}

function useStationDetails(codigo) {
  const [station, setStation] = useState(null);
  const [limites, setLimites] = useState([]);
  const [limitesIndisponiveis, setLimitesIndisponiveis] = useState(false);
  const [metadados, setMetadados] = useState(null);
  const [grandeza, setGrandeza] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    setStation(null);
    setLimites([]);
    setLimitesIndisponiveis(false);
    setMetadados(null);
    setLoading(true);
    setError("");

    async function carregarDetalhes() {
      try {
        const stationResult = await obterEstacao(codigo, {
          signal: controller.signal,
        });
        if (controller.signal.aborted) return;
        setStation(stationResult);
        setGrandeza((current) =>
          chooseGranularity(current, stationResult.grandezas),
        );

        const [limitResult, metadataResult] = await Promise.allSettled([
          obterLimitesEstacao(codigo, { signal: controller.signal }),
          obterMetadados({ signal: controller.signal }),
        ]);
        if (controller.signal.aborted) return;
        setLimites(limitResult.status === "fulfilled" ? limitResult.value : []);
        setLimitesIndisponiveis(limitResult.status === "rejected");
        setMetadados(
          metadataResult.status === "fulfilled" ? metadataResult.value : null,
        );
      } catch (requestError) {
        if (!controller.signal.aborted) setError(requestError.message);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    void carregarDetalhes();
    return () => controller.abort();
  }, [codigo]);

  return {
    station,
    limites,
    limitesIndisponiveis,
    metadados,
    grandeza,
    setGrandeza,
    loading,
    error,
  };
}

function useStationMeasurements(codigo, station, grandeza, periodoHoras) {
  const [serie, setSerie] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    setSerie(null);
    setError("");
    if (
      !station ||
      String(station.codigo) !== String(codigo) ||
      !grandeza ||
      !leiturasIntegradas(station)
    ) {
      setLoading(false);
      return () => controller.abort();
    }

    const fim = new Date();
    const inicio = new Date(fim.getTime() - periodoHoras * 60 * 60 * 1000);
    setLoading(true);

    async function carregarMedicoes() {
      try {
        const resultado = await listarMedicoesEstacao(codigo, {
          grandeza,
          inicio: inicio.toISOString(),
          fim: fim.toISOString(),
          signal: controller.signal,
        });
        if (!controller.signal.aborted) setSerie(resultado);
      } catch (requestError) {
        if (!controller.signal.aborted) setError(requestError.message);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    void carregarMedicoes();
    return () => controller.abort();
  }, [codigo, grandeza, periodoHoras, station]);

  return { serie, loading, error };
}

function MeasurementResult({ loading, error, serie, limite }) {
  if (loading) return <output>Carregando medições...</output>;
  if (error) {
    return (
      <p role="alert" className="station-detail-error">
        {error}
      </p>
    );
  }
  if (!serie) {
    return (
      <p className="station-detail-empty">
        Esta estação não informa grandezas para consulta.
      </p>
    );
  }
  return <MeasurementChart serie={serie} limite={limite} />;
}

function describeLastUpdate(integradas, latest) {
  if (!integradas) return MENSAGEM_SEM_LEITURAS.toLocaleLowerCase("pt-BR");
  const lastUpdated = latest?.atualizado_na_fonte_em || latest?.data_hora_utc;
  return lastUpdated ? formatDate(lastUpdated) : "sem leitura disponível";
}

function describeSeverityBadge(station, integradas) {
  if (!integradas) {
    return {
      className: "station-detail-severity-unknown",
      label: "Sem leituras",
    };
  }
  const severity = station.severidade || "NORMAL";
  return {
    className: severityClasses[severity] || severityClasses.NORMAL,
    label: station.severidade_rotulo || "Normal",
  };
}

export default function StationDetailRoute() {
  const { codigo } = useParams();
  const { onCloseInfoSheet } = useOutletContext();
  const [periodoHoras, setPeriodoHoras] = useState(24);
  const {
    station,
    limites,
    limitesIndisponiveis,
    metadados,
    grandeza,
    setGrandeza,
    loading,
    error,
  } = useStationDetails(codigo);
  const measurements = useStationMeasurements(
    codigo,
    station,
    grandeza,
    periodoHoras,
  );
  const {
    serie,
    loading: measurementLoading,
    error: measurementError,
  } = measurements;

  const matchingLimit = useMemo(
    () =>
      limites.find(
        (item) => item.grandeza === grandeza && item.tipo === "COTA",
      ),
    [limites, grandeza],
  );

  if (loading)
    return (
      <section className="station-detail">
        <output>Carregando dados da estação...</output>
      </section>
    );
  if (error) {
    return (
      <section className="station-detail">
        <button
          type="button"
          className="station-back-button"
          onClick={onCloseInfoSheet}
        >
          ← Voltar
        </button>
        <div className="station-detail-card" role="alert">
          <h2>Não foi possível abrir a estação</h2>
          <p>{error}</p>
        </div>
      </section>
    );
  }
  if (!station) return null;

  const latest = serie?.medicoes
    ? orderMeasurements(serie.medicoes).points.at(-1)
    : null;
  const typeLabel = stationTypeLabel(station);
  const sourceLabel = dataOriginLabel(metadados);
  const integradas = leiturasIntegradas(station);
  const provedor = nomeProvedor(station);
  const lastUpdatedLabel = describeLastUpdate(integradas, latest);
  const severityBadge = describeSeverityBadge(station, integradas);

  return (
    <section className="station-detail">
      <button
        type="button"
        className="station-back-button"
        onClick={onCloseInfoSheet}
      >
        ← <span className="only-desktop">Voltar ao painel</span>
        <span className="only-mobile">Voltar ao mapa</span>
      </button>
      <header className="station-detail-header">
        <div>
          {(!usaApiReal || metadados?.origem_dados === "simulado") && (
            <span className="demo-data-badge station-demo-badge">
              DEMONSTRAÇÃO · DADOS SIMULADOS
            </span>
          )}
          <p className="station-detail-eyebrow">
            Estação {station.codigo} · {typeLabel}
          </p>
          <h2>{station.nome}</h2>
          <p className="station-detail-muted">
            {[station.municipio, station.uf].filter(Boolean).join(" - ")}
            {station.rio ? ` · ${station.rio}` : ""}
          </p>
          <p className="station-detail-source">
            {sourceLabel}
            {provedor ? ` · leituras: ${provedor}` : ""}
            {" · última atualização: "}
            {lastUpdatedLabel}
          </p>
        </div>
        <span className={`station-detail-severity ${severityBadge.className}`}>
          {severityBadge.label}
        </span>
      </header>

      {station.alerta ? (
        <article className="station-detail-card station-alert-card">
          <h3>
            <i
              className="fa-solid fa-triangle-exclamation"
              aria-hidden="true"
            />{" "}
            Alerta ativo
          </h3>
          <p>{station.alerta.mensagem}</p>
          <p className="station-detail-muted">
            Classificação calculada pelas regras configuradas no HyBRo; não é um
            alerta oficial da Defesa Civil.
          </p>
          <p className="station-detail-muted">
            Emitido em {formatDate(station.alerta.emitido_em)}
          </p>
          {station.alerta.fatores?.length > 0 && (
            <ul>
              {station.alerta.fatores.map((factor, index) => (
                <li key={`${factor.descricao}-${index}`}>{factor.descricao}</li>
              ))}
            </ul>
          )}
        </article>
      ) : (
        <article className="station-detail-card">
          <h3>Situação atual</h3>
          <p>
            {integradas
              ? "Nenhum alerta ativo para esta estação."
              : "Sem leituras, não é possível avaliar a situação desta estação."}
          </p>
        </article>
      )}

      <article className="station-detail-card">
        <div className="station-section-heading">
          <div>
            <h3>Medições recentes</h3>
            <p className="station-detail-muted">
              Série do período escolhido, conforme dados disponibilizados pela
              fonte.
            </p>
          </div>
          <div className="station-measure-controls">
            {station.grandezas.length > 0 && (
              <label className="station-measure-select">
                <span>Grandeza</span>
                <select
                  value={grandeza || ""}
                  onChange={(event) => setGrandeza(event.target.value)}
                >
                  {station.grandezas.map((item) => (
                    <option key={item} value={item}>
                      {granularityLabels[item] || item}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {/* Sem leituras não há série; a grandeza ainda escolhe os limites. */}
            {integradas && (
              <label className="station-measure-select">
                <span>Período</span>
                <select
                  value={periodoHoras}
                  onChange={(event) =>
                    setPeriodoHoras(Number(event.target.value))
                  }
                >
                  <option value={24}>24 horas</option>
                  <option value={168}>7 dias</option>
                  <option value={720}>30 dias</option>
                </select>
              </label>
            )}
          </div>
        </div>
        {integradas ? (
          <MeasurementResult
            loading={measurementLoading}
            error={measurementError}
            serie={serie}
            limite={matchingLimit}
          />
        ) : (
          <p className="station-detail-empty">{explicarSemLeituras(station)}</p>
        )}
        {latest && (
          <p className="station-detail-muted">
            Consistência:{" "}
            {latest.consistencia === "CONSISTIDO" ? "consistida" : "bruta"}
            {latest.origem
              ? ` · origem: ${latest.origem.toLocaleLowerCase("pt-BR")}`
              : ""}
            {latest.status_fonte
              ? ` · status da fonte: ${latest.status_fonte}`
              : ""}
          </p>
        )}
      </article>

      {integradas && station.grandezas.includes("CHUVA") && (
        <MonthlyRainCard codigo={station.codigo} />
      )}

      <article className="station-detail-card">
        <h3>Limites cadastrados</h3>
        <p className="station-detail-muted">
          A ANA fornece medições, não estas cotas. Os limites são regras
          configuradas no HyBRo e podem ser ilustrativos; confira sua fonte
          antes de usá-los para decisões de segurança.
        </p>
        {grandeza ? (
          <LimitCards
            limites={limites}
            grandeza={grandeza}
            indisponiveis={limitesIndisponiveis}
          />
        ) : (
          <p className="station-detail-empty">
            Nenhuma medição ou regra disponível.
          </p>
        )}
      </article>

      <CivilDefenseWarning />
    </section>
  );
}
