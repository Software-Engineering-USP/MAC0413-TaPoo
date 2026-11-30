import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Outlet, Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";
import SavedPlacesRoute from "./SavedPlacesRoute";

function renderRoute(context) {
  return render(
    <MemoryRouter initialEntries={["/locais"]}>
      <Routes>
        <Route element={<Outlet context={context} />}>
          <Route path="/locais" element={<SavedPlacesRoute />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

describe("SavedPlacesRoute", () => {
  it("exibe mensagem de estado vazio e fecha o painel ao voltar ao mapa", () => {
    const onCloseInfoSheet = vi.fn();
    renderRoute({
      savedPlaces: [],
      situacoes: {},
      onSavePlace: vi.fn(),
      onSelectSavedPlace: vi.fn(),
      onRequestRemovePlace: vi.fn(),
      onCloseInfoSheet,
    });

    expect(
      screen.getByText(/Você ainda não salvou nenhum local/),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Voltar ao mapa" }));
    expect(onCloseInfoSheet).toHaveBeenCalledOnce();
  });

  it("oculta a mensagem vazia quando há locais salvos", () => {
    renderRoute({
      savedPlaces: [{ name: "Casa", center: [-23.5, -46.6], zoom: 14 }],
      situacoes: {},
      onSavePlace: vi.fn(),
      onSelectSavedPlace: vi.fn(),
      onRequestRemovePlace: vi.fn(),
      onCloseInfoSheet: vi.fn(),
    });

    expect(screen.getByText("Casa")).toBeInTheDocument();
    expect(
      screen.queryByText(/Você ainda não salvou nenhum local/),
    ).not.toBeInTheDocument();
  });
});
