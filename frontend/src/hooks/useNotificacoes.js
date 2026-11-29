import { useCallback, useEffect, useState } from "react";
import {
  ORDEM_SEVERIDADE,
  chaveLocal,
  descreverSituacao,
} from "../situacaoLocal";

const CHAVE_ATIVADAS = "aquaWatchNotificacoesAtivas";
const CHAVE_NOTIFICADAS = "aquaWatchSeveridadesNotificadas";

/** A partir de qual severidade um local salvo gera notificação. */
const SEVERIDADE_MINIMA = ORDEM_SEVERIDADE.indexOf("ALERTA");

const suportado = typeof window !== "undefined" && "Notification" in window;

function lerJson(chave, padrao) {
  try {
    const valor = localStorage.getItem(chave);
    return valor === null ? padrao : JSON.parse(valor);
  } catch {
    return padrao;
  }
}

function gravarJson(chave, valor) {
  try {
    localStorage.setItem(chave, JSON.stringify(valor));
  } catch (error) {
    console.error("Unable to store notification settings.", error);
  }
}

/**
 * Notificações do navegador quando um local salvo passa a ter uma estação em
 * Alerta ou Emergência num raio de `RAIO_LOCAL_KM` (5 km), ou quando a situação dele piora.
 *
 * Funcionam enquanto a página está aberta (mesmo em segundo plano): a situação é
 * reconsultada periodicamente por `useSituacaoLocais`. Não há push com a aba fechada.
 */
export default function useNotificacoes(savedPlaces, situacoes) {
  const [permissao, setPermissao] = useState(() =>
    suportado ? Notification.permission : "unsupported",
  );
  const [ativadas, setAtivadas] = useState(
    () => suportado && lerJson(CHAVE_ATIVADAS, false) === true,
  );
  const ligadas = ativadas && permissao === "granted";

  useEffect(() => {
    gravarJson(CHAVE_ATIVADAS, ativadas);
  }, [ativadas]);

  useEffect(() => {
    if (!ligadas) return;

    const notificadas = lerJson(CHAVE_NOTIFICADAS, {});
    const atualizadas = { ...notificadas };

    savedPlaces.forEach((place) => {
      const chave = chaveLocal(place);
      const situacao = situacoes[chave];
      if (situacao?.estado !== "ok") return;

      const nivel = ORDEM_SEVERIDADE.indexOf(situacao.severidade);
      const anterior = notificadas[chave] ?? 0;
      atualizadas[chave] = nivel;
      if (nivel < SEVERIDADE_MINIMA || nivel <= anterior) return;

      try {
        new Notification(`${situacao.rotulo}: ${place.name}`, {
          body: `${descreverSituacao(situacao)}. Abra o AquaWatch para ver as estações.`,
          tag: `aquawatch-${chave}`,
        });
      } catch (error) {
        console.error("Unable to show notification.", error);
      }
    });

    gravarJson(CHAVE_NOTIFICADAS, atualizadas);
  }, [ligadas, savedPlaces, situacoes]);

  const alternar = useCallback(async () => {
    if (!suportado) return;
    if (ativadas) {
      setAtivadas(false);
      return;
    }
    const resultado =
      Notification.permission === "default"
        ? await Notification.requestPermission()
        : Notification.permission;
    setPermissao(resultado);
    if (resultado === "granted") {
      // Começa do zero: o que já está em alerta é avisado logo ao ativar.
      gravarJson(CHAVE_NOTIFICADAS, {});
      setAtivadas(true);
    }
  }, [ativadas]);

  return { suportado, permissao, ligadas, alternar };
}
