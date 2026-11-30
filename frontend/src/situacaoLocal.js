/** Situação de um local salvo a partir das estações reais em volta dele. */

// ~escala de bairro: alerta de cota vale para o trecho do rio perto da estação,
// e coincide com a busca "perto de mim" do mapa.
export const RAIO_LOCAL_KM = 5;

/** De quanto em quanto tempo o mapa e os locais salvos voltam a consultar a API. */
export const INTERVALO_ATUALIZACAO_MS = 5 * 60 * 1000;

export const ORDEM_SEVERIDADE = ["NORMAL", "ATENCAO", "ALERTA", "EMERGENCIA"];

/** Raios que a pessoa pode escolher para um local salvo (a API aceita até 50 km). */
export const RAIOS_LOCAL_KM = [1, 2, 5, 10, 20, 50];

/** Raio do local; locais antigos, sem raio, usam o padrão. */
export function raioDoLocal(place) {
  return Number.isFinite(place?.raioKm) && place.raioKm > 0
    ? place.raioKm
    : RAIO_LOCAL_KM;
}

/**
 * Identifica a consulta de situação de um local: centro e raio.
 * Com o raio padrão a chave é só o centro, como antes do raio por local.
 */
export function chaveLocal(place) {
  const centro = place.center.join(",");
  const raio = raioDoLocal(place);
  return raio === RAIO_LOCAL_KM ? centro : `${centro}@${raio}`;
}

/** O inverso de `chaveLocal`: centro e raio a consultar. */
export function lerChaveLocal(chave) {
  const [centro, raio] = chave.split("@");
  const [lat, lon] = centro.split(",").map(Number);
  return { lat, lon, raioKm: raio ? Number(raio) : RAIO_LOCAL_KM };
}

/** Resume as estações próximas pela severidade mais alta entre elas. */
export function resumirSituacao(estacoes, raioKm = RAIO_LOCAL_KM) {
  if (!estacoes.length) return { estado: "sem-estacoes", raioKm };

  const pior = estacoes.reduce((atual, estacao) =>
    ORDEM_SEVERIDADE.indexOf(estacao.severidade) >
    ORDEM_SEVERIDADE.indexOf(atual.severidade)
      ? estacao
      : atual,
  );
  return {
    estado: "ok",
    severidade: pior.severidade,
    rotulo: pior.severidade_rotulo,
    estacoes: estacoes.length,
    raioKm,
  };
}

export function descreverSituacao(situacao) {
  const raio = situacao?.raioKm ?? RAIO_LOCAL_KM;
  switch (situacao?.estado) {
    case "ok": {
      const estacoes =
        situacao.estacoes === 1 ? "1 estação" : `${situacao.estacoes} estações`;
      return `${situacao.rotulo} · ${estacoes} em ${raio} km`;
    }
    case "sem-estacoes":
      return `Sem estações em ${raio} km`;
    case "erro":
      return "Situação indisponível";
    default:
      return "Consultando estações próximas…";
  }
}

/** Sufixo de classe CSS: a severidade em minúsculas, ou o estado da consulta. */
export function classeSituacao(situacao) {
  return situacao?.estado === "ok"
    ? situacao.severidade.toLowerCase()
    : (situacao?.estado ?? "carregando");
}
