import { useEffect, useState } from "react";
import { listarMedicoesEstacao } from "../api/cliente";
import {
  MENSAGEM_SEM_LEITURAS,
  explicarSemLeituras,
  leiturasIntegradas,
  nomeProvedor,
} from "../leituras";

const severityStyles = {
  NORMAL: "text-emerald-700 bg-emerald-50",
  ATENCAO: "text-amber-700 bg-amber-50",
  ALERTA: "text-orange-700 bg-orange-50",
  EMERGENCIA: "text-red-700 bg-red-50",
};

function formatValue(value, digits = 1) {
  return new Intl.NumberFormat("pt-BR", {
    maximumFractionDigits: digits,
  }).format(value);
}

function formatMeasurementTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString("pt-BR", {
    dateStyle: "short",
    timeStyle: "short",
  });
}

async function loadMeasurement(codigo, grandeza, inicio, fim, signal) {
  try {
    const series = await listarMedicoesEstacao(codigo, {
      grandeza,
      inicio: inicio.toISOString(),
      fim: fim.toISOString(),
      signal,
    });
    return { series, error: null };
  } catch (error) {
    if (error.name === "AbortError") throw error;
    return { series: null, error };
  }
}

function getMeasurementMessage({
  status,
  result,
  measures,
  unavailableMessage,
  value,
}) {
  if (!measures) return unavailableMessage;
  if (status === "sem-leituras") return MENSAGEM_SEM_LEITURAS;
  if (status === "loading") return "Carregando...";
  if (result?.error) return "Medi\u00e7\u00e3o indispon\u00edvel";
  if (!result?.series) return unavailableMessage;
  return value;
}

function MeasurementCard({
  label,
  icon,
  iconClassName,
  status,
  result,
  measures,
  unavailableMessage,
  value,
  timestamp,
  source,
  variation,
}) {
  const message = getMeasurementMessage({
    status,
    result,
    measures,
    unavailableMessage,
    value,
  });
  const isLoading = status === "loading" || status === "sem-leituras";
  const hasError = Boolean(result?.error);

  return (
    <div className="dashboard-grid-card rounded-xl border border-slate-100 bg-slate-50 p-3">
      <span className="mb-1 block text-[11px] font-medium text-slate-400">
        {label}
      </span>
      <div className="flex items-center gap-3">
        <i className={`${icon} text-2xl ${iconClassName}`} aria-hidden="true" />
        <div>
          <p
            className={`text-sm ${isLoading || hasError ? "text-slate-500" : "font-bold text-slate-800"}`}
          >
            {message}
          </p>
          {timestamp && (
            <p className="mt-0.5 text-[11px] text-slate-500">
              Medido {formatMeasurementTime(timestamp)}
              {source ? ` \u00b7 ${source}` : ""}
            </p>
          )}
          {variation !== null && variation !== undefined && (
            <p className="mt-0.5 text-[11px] text-slate-500">
              {"Varia\u00e7\u00e3o: "}
              {variation > 0 ? "+" : ""}
              {formatValue(variation)} cm em 6h
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

async function loadStationMeasurements(station, signal) {
  const fim = new Date();
  const inicio = new Date(fim.getTime() - 6 * 60 * 60 * 1000);
  const grandezas = station.grandezas ?? [];
  const requests = ["CHUVA", "NIVEL"].map((grandeza) =>
    grandezas.includes(grandeza)
      ? loadMeasurement(station.codigo, grandeza, inicio, fim, signal)
      : Promise.resolve({ series: null, error: null }),
  );
  return Promise.all(requests);
}

export default function SelectedStationStatus({ station }) {
  const [measurements, setMeasurements] = useState({ status: "idle" });

  useEffect(() => {
    if (!station) {
      setMeasurements({ status: "idle" });
      return undefined;
    }

    if (!leiturasIntegradas(station)) {
      setMeasurements({ status: "sem-leituras" });
      return undefined;
    }

    const controller = new AbortController();
    setMeasurements({ status: "loading" });
    loadStationMeasurements(station, controller.signal)
      .then(([chuva, nivel]) => {
        if (!controller.signal.aborted) {
          setMeasurements({ status: "success", chuva, nivel });
        }
      })
      .catch((error) => {
        if (!controller.signal.aborted && error.name !== "AbortError") {
          setMeasurements({ status: "error" });
        }
      });

    return () => controller.abort();
  }, [station]);

  if (!station) {
    return (
      <section className="dashboard-card rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-bold text-slate-800">
          {"Situa\u00e7\u00e3o da esta\u00e7\u00e3o"}
        </h2>
        <p className="mt-2 text-sm text-slate-500">
          {
            "Selecione uma esta\u00e7\u00e3o no mapa para consultar a condi\u00e7\u00e3o atual e o n\u00edvel do rio."
          }
        </p>
      </section>
    );
  }

  const chuva = measurements.status === "success" ? measurements.chuva : null;
  const nivel = measurements.status === "success" ? measurements.nivel : null;
  const chuvaLeituras = chuva?.series?.medicoes ?? [];
  const nivelLeituras = nivel?.series?.medicoes ?? [];
  const chuvaAcumulada = chuvaLeituras.reduce(
    (total, leitura) => total + leitura.valor,
    0,
  );
  const nivelAtual = nivelLeituras.at(-1);
  const variacaoNivel =
    nivelLeituras.length > 1 ? nivelAtual.valor - nivelLeituras[0].valor : null;
  const integradas = leiturasIntegradas(station);
  // Sem leituras não há como dizer que está "Normal".
  const severityClass = integradas
    ? (severityStyles[station.severidade] ?? severityStyles.NORMAL)
    : "text-slate-600 bg-slate-100";
  const severityLabel = integradas
    ? station.severidade_rotulo || "Normal"
    : "Sem leituras";
  // Com leituras, a série nula já diz que a estação não mede a grandeza.
  const mede = (grandeza) =>
    integradas || (station.grandezas ?? []).includes(grandeza);
  const source = nomeProvedor(station);

  return (
    <section className="dashboard-card rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 pb-3">
        <div>
          <h2 className="text-base font-bold text-slate-800">
            {station.nome || `Esta\u00e7\u00e3o ${station.codigo}`}
          </h2>
          <p className="mt-1 text-xs text-slate-500">
            {[station.municipio, station.uf].filter(Boolean).join(", ")}
            {station.rio ? ` \u00b7 ${station.rio}` : ""}
          </p>
        </div>
        <span
          className={`rounded-full px-2.5 py-1 text-xs font-bold ${severityClass}`}
        >
          {severityLabel}
        </span>
      </div>

      {station.alerta?.mensagem && (
        <p className="mb-4 rounded-xl bg-slate-50 p-3 text-xs leading-relaxed text-slate-700">
          {station.alerta.mensagem}
        </p>
      )}

      <div className="dashboard-grid grid grid-cols-2 gap-4">
        <MeasurementCard
          label={"CHUVA NAS \u00daLTIMAS 6H"}
          icon="fa-solid fa-cloud-showers-heavy"
          iconClassName="text-slate-600"
          status={measurements.status}
          result={chuva}
          measures={mede("CHUVA")}
          unavailableMessage={"Esta esta\u00e7\u00e3o n\u00e3o mede chuva"}
          value={
            chuvaLeituras.length
              ? `${formatValue(chuvaAcumulada)} mm`
              : "Sem leitura recente"
          }
          timestamp={chuvaLeituras.at(-1)?.data_hora_utc}
          source={source}
        />
        <MeasurementCard
          label={"N\u00cdVEL DO RIO"}
          icon="fa-solid fa-water"
          iconClassName="text-sky-600"
          status={measurements.status}
          result={nivel}
          measures={mede("NIVEL")}
          unavailableMessage={
            "Esta esta\u00e7\u00e3o n\u00e3o mede n\u00edvel do rio"
          }
          value={
            nivelAtual
              ? `${formatValue(nivelAtual.valor / 100, 2)} m`
              : "Sem leitura recente"
          }
          timestamp={nivelAtual?.data_hora_utc}
          source={source}
          variation={variacaoNivel}
        />
      </div>

      {measurements.status === "sem-leituras" && (
        <p className="mt-3 text-xs leading-relaxed text-slate-500">
          {explicarSemLeituras(station)}
        </p>
      )}

      {measurements.status === "error" && (
        <output className="mt-3 block text-xs text-amber-700">
          {
            "N\u00e3o foi poss\u00edvel carregar as medi\u00e7\u00f5es recentes."
          }
        </output>
      )}
    </section>
  );
}
