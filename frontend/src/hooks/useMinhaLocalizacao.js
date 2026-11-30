import { useCallback, useEffect, useState } from "react";

const CHAVE_ATIVA = "aquaWatchLocalizacaoAtiva";

const OPCOES = { enableHighAccuracy: false, timeout: 15000, maximumAge: 60000 };

const MENSAGENS_ERRO = {
  1: "Permita o acesso à localização para ver onde você está no mapa.",
  2: "Não foi possível determinar sua localização. Tente novamente.",
  3: "A localização demorou demais. Tente novamente.",
};

function geolocalizacao() {
  return typeof navigator === "undefined" ? undefined : navigator.geolocation;
}

function lerPreferencia() {
  try {
    return localStorage.getItem(CHAVE_ATIVA) === "true";
  } catch {
    return false;
  }
}

function gravarPreferencia(ativa) {
  try {
    if (ativa) localStorage.setItem(CHAVE_ATIVA, "true");
    else localStorage.removeItem(CHAVE_ATIVA);
  } catch {
    // Sem armazenamento local, a preferência vale só nesta visita.
  }
}

/**
 * Posição do usuário enquanto a localização estiver ligada.
 *
 * A escolha de ligar fica salva no navegador; o navegador continua pedindo a
 * permissão. Sem permissão, a localização é desligada e o erro explica o motivo.
 */
export default function useMinhaLocalizacao() {
  const suportada = Boolean(geolocalizacao());
  const [ativa, setAtiva] = useState(() => suportada && lerPreferencia());
  const [posicao, setPosicao] = useState(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    const geo = geolocalizacao();
    if (!ativa || !geo) {
      setPosicao(null);
      return undefined;
    }

    const id = geo.watchPosition(
      ({ coords }) => {
        setPosicao({
          lat: coords.latitude,
          lon: coords.longitude,
          precisao: coords.accuracy,
        });
        setErro("");
      },
      (error) => {
        setErro(
          MENSAGENS_ERRO[error.code] ||
            "Não foi possível obter sua localização.",
        );
        if (error.code === 1) {
          setAtiva(false);
          gravarPreferencia(false);
        }
      },
      OPCOES,
    );
    return () => geo.clearWatch(id);
  }, [ativa]);

  const ativar = useCallback(() => {
    if (!geolocalizacao()) {
      setErro("Este navegador não oferece suporte à localização.");
      return;
    }
    setErro("");
    setAtiva(true);
    gravarPreferencia(true);
  }, []);

  const desativar = useCallback(() => {
    setAtiva(false);
    setErro("");
    gravarPreferencia(false);
  }, []);

  return { suportada, ativa, posicao, erro, ativar, desativar };
}
