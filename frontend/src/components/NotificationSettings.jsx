import { useEffect, useState } from "react";
import {
  listarPreferenciasNotificacao,
  salvarPreferenciaNotificacao,
} from "../api/cliente";

const PREFERENCIA_PADRAO = {
  ativa: false,
  severidade_minima: "ALERTA",
};

const SEVERIDADES = [
  { valor: "ATENCAO", rotulo: "Atenção" },
  { valor: "ALERTA", rotulo: "Alerta" },
  { valor: "EMERGENCIA", rotulo: "Emergência" },
];

export default function NotificationSettings({ token, email }) {
  const [preference, setPreference] = useState(PREFERENCIA_PADRAO);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [saveError, setSaveError] = useState("");
  const [status, setStatus] = useState("");
  const [loadAttempt, setLoadAttempt] = useState(0);

  useEffect(() => {
    let isCurrent = true;
    setIsLoading(true);
    setLoadError("");
    setSaveError("");
    setStatus("");
    setPreference(PREFERENCIA_PADRAO);
    listarPreferenciasNotificacao(token)
      .then((preferences) => {
        if (!isCurrent) return;
        const emailPreference = preferences.find(
          (item) => item.canal === "EMAIL",
        );
        setPreference(emailPreference ?? PREFERENCIA_PADRAO);
      })
      .catch(() => {
        if (isCurrent) {
          setLoadError("Não foi possível carregar suas preferências de aviso.");
        }
      })
      .finally(() => {
        if (isCurrent) setIsLoading(false);
      });

    return () => {
      isCurrent = false;
    };
  }, [token, loadAttempt]);

  const savePreference = async (event) => {
    event.preventDefault();
    if (isLoading || isSaving || loadError) return;
    setSaveError("");
    setStatus("");
    setIsSaving(true);
    try {
      const saved = await salvarPreferenciaNotificacao(token, "EMAIL", {
        ativa: preference.ativa,
        severidade_minima: preference.severidade_minima,
      });
      setPreference(saved);
      setStatus("Sua preferência de avisos foi salva na conta.");
    } catch {
      setSaveError(
        "Não foi possível salvar. Verifique sua conexão e tente novamente.",
      );
    } finally {
      setIsSaving(false);
    }
  };

  const retryLoad = () => setLoadAttempt((attempt) => attempt + 1);
  const controlsDisabled = isLoading || isSaving || Boolean(loadError);

  return (
    <form className="space-y-4" onSubmit={savePreference}>
      <div className="rounded-2xl bg-slate-50 p-4">
        <p className="text-sm font-semibold text-slate-800">
          Avisos por e-mail
        </p>
        <p className="mt-1 text-xs leading-relaxed text-slate-600">
          Receber avisos no endereço associado à sua conta: {email}.
        </p>
      </div>

      <div className="flex items-start gap-3 rounded-xl border border-slate-200 p-3">
        <input
          id="emailNotificationsEnabled"
          type="checkbox"
          checked={preference.ativa}
          onChange={(event) =>
            setPreference((current) => ({
              ...current,
              ativa: event.target.checked,
            }))
          }
          disabled={controlsDisabled}
          className="mt-0.5 size-4 accent-sky-700"
        />
        <div>
          <label
            htmlFor="emailNotificationsEnabled"
            className="block text-sm font-semibold text-slate-800"
          >
            Ativar avisos por e-mail
          </label>
          <span className="mt-1 block text-xs leading-relaxed text-slate-600">
            A preferência será vinculada à sua conta.
          </span>
        </div>
      </div>

      <label className="block text-xs font-semibold text-slate-700">
        <span className="block">Severidade mínima</span>
        <select
          value={preference.severidade_minima}
          onChange={(event) =>
            setPreference((current) => ({
              ...current,
              severidade_minima: event.target.value,
            }))
          }
          disabled={controlsDisabled || !preference.ativa}
          className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm"
        >
          {SEVERIDADES.map((severity) => (
            <option key={severity.valor} value={severity.valor}>
              {severity.rotulo}
            </option>
          ))}
        </select>
      </label>

      <p className="text-xs leading-relaxed text-slate-600">
        Enviamos um aviso quando uma estação dentro do raio de um local salvo
        abre um alerta ou tem o alerta agravado, desde que a severidade atinja
        ou supere o mínimo escolhido. O envio depende da configuração do serviço
        de e-mail e não substitui os canais oficiais da Defesa Civil.
      </p>

      {isLoading && (
        <output className="block text-xs text-slate-600" aria-live="polite">
          Carregando preferências…
        </output>
      )}
      {loadError && (
        <p className="text-xs leading-relaxed text-red-700" role="alert">
          {loadError}
        </p>
      )}
      {loadError && (
        <button
          type="button"
          onClick={retryLoad}
          disabled={isLoading}
          className="w-full rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-700 disabled:opacity-60"
        >
          Tentar novamente
        </button>
      )}
      {saveError && (
        <p className="text-xs leading-relaxed text-red-700" role="alert">
          {saveError}
        </p>
      )}
      {status && (
        <output className="block text-xs text-emerald-800" aria-live="polite">
          {status}
        </output>
      )}

      <button
        type="submit"
        disabled={isLoading || isSaving || Boolean(loadError)}
        className="w-full rounded-xl bg-sky-700 px-4 py-3 text-sm font-bold text-white transition hover:bg-sky-800 disabled:cursor-wait disabled:opacity-60"
      >
        {isSaving ? "Salvando…" : "Salvar preferências"}
      </button>
    </form>
  );
}
