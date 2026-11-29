import { describe, expect, it } from "vitest";
import {
  RAIO_LOCAL_KM,
  chaveLocal,
  classeSituacao,
  descreverSituacao,
  resumirSituacao,
} from "./situacaoLocal";

describe("situação dos locais salvos", () => {
  it("gera uma chave estável usando as coordenadas", () => {
    expect(chaveLocal({ center: [-23.5, -46.6] })).toBe("-23.5,-46.6");
  });

  it("representa a ausência de estações próximas", () => {
    const situacao = resumirSituacao([]);
    expect(situacao).toEqual({ estado: "sem-estacoes" });
    expect(descreverSituacao(situacao)).toBe(
      `Sem estações em ${RAIO_LOCAL_KM} km`,
    );
    expect(classeSituacao(situacao)).toBe("sem-estacoes");
  });

  it("resume a maior severidade e mantém a quantidade de estações", () => {
    const situacao = resumirSituacao([
      { severidade: "ATENCAO", severidade_rotulo: "Atenção" },
      { severidade: "EMERGENCIA", severidade_rotulo: "Emergência" },
      { severidade: "NORMAL", severidade_rotulo: "Normal" },
    ]);

    expect(situacao).toMatchObject({
      estado: "ok",
      severidade: "EMERGENCIA",
      rotulo: "Emergência",
      estacoes: 3,
    });
    expect(descreverSituacao(situacao)).toBe(
      `Emergência · 3 estações em ${RAIO_LOCAL_KM} km`,
    );
    expect(classeSituacao(situacao)).toBe("emergencia");
  });

  it("formata a situação de uma estação e os estados temporários", () => {
    expect(
      descreverSituacao({
        estado: "ok",
        severidade: "NORMAL",
        rotulo: "Normal",
        estacoes: 1,
      }),
    ).toBe(`Normal · 1 estação em ${RAIO_LOCAL_KM} km`);
    expect(descreverSituacao({ estado: "erro" })).toBe(
      "Situação indisponível",
    );
    expect(descreverSituacao(undefined)).toBe(
      "Consultando estações próximas…",
    );
    expect(classeSituacao({ estado: "erro" })).toBe("erro");
    expect(classeSituacao(undefined)).toBe("carregando");
  });
});
