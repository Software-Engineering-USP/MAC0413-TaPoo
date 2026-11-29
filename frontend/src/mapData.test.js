import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  defaultSavedPlaces,
  isValidPlace,
  loadSavedPlaces,
  rivers,
} from "./mapData";

describe("dados do mapa e locais salvos", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("valida locais com nome, coordenadas e zoom", () => {
    expect(
      isValidPlace({ name: "Casa", center: [-23.5, -46.6], zoom: 14 }),
    ).toBe(true);
    expect(isValidPlace(null)).toBeFalsy();
    expect(isValidPlace({ name: 12, center: [-23.5, -46.6], zoom: 14 })).toBe(
      false,
    );
    expect(isValidPlace({ name: "Casa", center: [-23.5], zoom: 14 })).toBe(
      false,
    );
    expect(isValidPlace({ name: "Casa", center: [-23.5, "x"], zoom: 14 })).toBe(
      false,
    );
    expect(
      isValidPlace({ name: "Casa", center: [-23.5, -46.6], zoom: NaN }),
    ).toBe(false);
  });

  it("usa os locais padrão quando ainda não há dados salvos", () => {
    expect(loadSavedPlaces()).toBe(defaultSavedPlaces);
  });

  it("carrega uma lista válida do armazenamento local", () => {
    const places = [{ name: "Casa", center: [-23.5, -46.6], zoom: 14 }];
    localStorage.setItem("aquaWatchSavedPlaces", JSON.stringify(places));
    expect(loadSavedPlaces()).toEqual(places);
  });

  it("ignora JSON inválido ou locais inválidos", () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    localStorage.setItem("aquaWatchSavedPlaces", "{");
    expect(loadSavedPlaces()).toBe(defaultSavedPlaces);
    expect(error).toHaveBeenCalled();

    localStorage.setItem("aquaWatchSavedPlaces", JSON.stringify([{}]));
    expect(loadSavedPlaces()).toBe(defaultSavedPlaces);
  });

  it("expõe rios com coordenadas para desenhar no mapa", () => {
    expect(rivers.length).toBeGreaterThan(0);
    expect(rivers.every((river) => river.coordinates.length > 1)).toBe(true);
  });
});
