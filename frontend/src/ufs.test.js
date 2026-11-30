import { describe, expect, it } from "vitest";
import { descreverUf, stateOptions } from "./ufs";

describe("UFs", () => {
  it("lista as 27 unidades da Federação", () => {
    expect(stateOptions).toHaveLength(27);
    expect(new Set(stateOptions.map(([uf]) => uf)).size).toBe(27);
  });

  it("descreve a UF pelo nome e mantém siglas desconhecidas", () => {
    expect(descreverUf("SP")).toBe("São Paulo (SP)");
    expect(descreverUf("XX")).toBe("XX");
  });
});
