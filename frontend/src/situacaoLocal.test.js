import { describe, expect, it } from "vitest";
import {
  RAIO_LOCAL_KM,
  chaveLocal,
  classeSituacao,
  descreverSituacao,
  lerChaveLocal,
  raioDoLocal,
  resumirSituacao,
} from "./situacaoLocal";

describe("situação dos locais salvos", () => {
  it("gera uma chave estável usando as coordenadas", () => {
    expect(chaveLocal({ center: [-23.5, -46.6] })).toBe("-23.5,-46.6");
  });

  it("representa a ausência de estações próximas", () => {
    const situacao = resumirSituacao([]);
    expect(situacao).toEqual({ estado: "sem-estacoes", raioKm: 5 });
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
    expect(descreverSituacao({ estado: "erro" })).toBe("Situação indisponível");
    expect(descreverSituacao(undefined)).toBe("Consultando estações próximas…");
    expect(classeSituacao({ estado: "erro" })).toBe("erro");
    expect(classeSituacao(undefined)).toBe("carregando");
  });
});

describe("raio por local", () => {
  const centro = [-23.5, -46.6];

  it("usa o raio do local ou o padrão", () => {
    expect(raioDoLocal({ center: centro, raioKm: 20 })).toBe(20);
    expect(raioDoLocal({ center: centro })).toBe(RAIO_LOCAL_KM);
    expect(raioDoLocal({ center: centro, raioKm: 0 })).toBe(RAIO_LOCAL_KM);
  });

  it("a chave só ganha o raio quando ele não é o padrão", () => {
    expect(chaveLocal({ center: centro })).toBe("-23.5,-46.6");
    expect(chaveLocal({ center: centro, raioKm: RAIO_LOCAL_KM })).toBe(
      "-23.5,-46.6",
    );
    expect(chaveLocal({ center: centro, raioKm: 20 })).toBe("-23.5,-46.6@20");
    expect(lerChaveLocal("-23.5,-46.6@20")).toEqual({
      lat: -23.5,
      lon: -46.6,
      raioKm: 20,
    });
    expect(lerChaveLocal("-23.5,-46.6")).toEqual({
      lat: -23.5,
      lon: -46.6,
      raioKm: RAIO_LOCAL_KM,
    });
  });

  it("descreve a situação com o raio consultado", () => {
    const estacoes = [{ severidade: "ALERTA", severidade_rotulo: "Alerta" }];
    expect(descreverSituacao(resumirSituacao(estacoes, 20))).toBe(
      "Alerta · 1 estação em 20 km",
    );
    expect(descreverSituacao(resumirSituacao([], 2))).toBe(
      "Sem estações em 2 km",
    );
  });
});
