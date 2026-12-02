// Quem publica as leituras de cada estação e se o app já as busca (#244).
//
// A API informa `provedor_leituras` (ANA, CEMADEN ou null) e `leituras_integradas`.
// Estação sem leituras integradas não tem a quem pedir medições: isso é diferente de
// "sem leitura recente", que indica uma estação que deveria ter transmitido e não o fez.

const nomesProvedores = {
  ANA: "ANA",
  CEMADEN: "Cemaden",
};

export const MENSAGEM_SEM_LEITURAS = "Leituras ainda não integradas";

export function leiturasIntegradas(station) {
  // Respostas sem o campo (API antiga) continuam como antes: com leituras.
  return station?.leituras_integradas !== false;
}

export function nomeProvedor(station) {
  return nomesProvedores[station?.provedor_leituras] || null;
}

export function explicarSemLeituras(station) {
  const provedor = nomeProvedor(station);
  return provedor
    ? `As leituras desta estação são publicadas pelo ${provedor}, que ainda não está integrado ao app.`
    : "As leituras desta estação ainda não estão integradas ao app.";
}
