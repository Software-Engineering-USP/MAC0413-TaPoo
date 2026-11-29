import { useEffect, useState } from "react";
import { listarEstacoesProximas } from "../api/cliente";
import {
  INTERVALO_ATUALIZACAO_MS,
  RAIO_LOCAL_KM,
  chaveLocal,
  resumirSituacao,
} from "../situacaoLocal";

/** Situação de cada local salvo, indexada por `chaveLocal(place)`. */
export default function useSituacaoLocais(places) {
  const [situacoes, setSituacoes] = useState({});
  const chaves = [...new Set(places.map(chaveLocal))].join("|");
  const [rodada, setRodada] = useState(0);

  // Reconsulta periodicamente, para a situação (e as notificações) acompanharem a API.
  useEffect(() => {
    const intervalo = window.setInterval(
      () => setRodada((atual) => atual + 1),
      INTERVALO_ATUALIZACAO_MS,
    );
    return () => window.clearInterval(intervalo);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const lista = chaves ? chaves.split("|") : [];
    setSituacoes((atuais) =>
      Object.fromEntries(
        lista.map((chave) => [
          chave,
          atuais[chave] ?? { estado: "carregando" },
        ]),
      ),
    );

    const carregar = async (chave) => {
      const [lat, lon] = chave.split(",").map(Number);
      let situacao;
      try {
        const estacoes = await listarEstacoesProximas({
          lat,
          lon,
          raioKm: RAIO_LOCAL_KM,
          signal: controller.signal,
        });
        situacao = resumirSituacao(estacoes);
      } catch {
        situacao = { estado: "erro" };
      }
      if (controller.signal.aborted) return;
      setSituacoes((atuais) => ({ ...atuais, [chave]: situacao }));
    };

    lista.forEach((chave) => {
      void carregar(chave);
    });

    return () => controller.abort();
  }, [chaves, rodada]);

  return situacoes;
}
