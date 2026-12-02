import { describe, expect, it } from "vitest";
import {
  explicarSemLeituras,
  leiturasIntegradas,
  nomeProvedor,
} from "./leituras";

describe("leituras", () => {
  it("só considera sem leituras quando a API diz explicitamente", () => {
    expect(leiturasIntegradas({ leituras_integradas: true })).toBe(true);
    expect(leiturasIntegradas({ leituras_integradas: false })).toBe(false);
    // API sem o campo: mantém o comportamento anterior.
    expect(leiturasIntegradas({})).toBe(true);
    expect(leiturasIntegradas(null)).toBe(true);
  });

  it("nomeia o provedor e explica a ausência de leituras", () => {
    expect(nomeProvedor({ provedor_leituras: "CEMADEN" })).toBe("Cemaden");
    expect(nomeProvedor({ provedor_leituras: "ANA" })).toBe("ANA");
    expect(nomeProvedor({ provedor_leituras: null })).toBeNull();
    expect(explicarSemLeituras({ provedor_leituras: "CEMADEN" })).toBe(
      "As leituras desta estação são publicadas pelo Cemaden, que ainda não está integrado ao app.",
    );
    expect(explicarSemLeituras({})).toBe(
      "As leituras desta estação ainda não estão integradas ao app.",
    );
  });
});
