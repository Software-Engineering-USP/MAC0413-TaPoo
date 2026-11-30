import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import MobileNavigation from "./MobileNavigation";

function renderNav(initialEntry, props = {}) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <MobileNavigation
        isInfoSheetOpen={false}
        isLocationsOpen={false}
        onCloseSheet={vi.fn()}
        {...props}
      />
    </MemoryRouter>,
  );
}

describe("MobileNavigation", () => {
  it("marca o link ativo conforme a rota atual", () => {
    const { unmount } = renderNav("/");
    expect(screen.getByRole("link", { name: "Mapa" })).toHaveClass("active");
    expect(screen.getByRole("link", { name: "Locais" })).not.toHaveClass(
      "active",
    );
    unmount();

    const { unmount: unmountLocais } = renderNav("/locais", {
      isLocationsOpen: true,
    });
    expect(screen.getByRole("link", { name: "Locais" })).toHaveClass("active");
    expect(screen.getByRole("link", { name: "Locais" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    unmountLocais();

    renderNav("/informacoes", { isInfoSheetOpen: true });
    expect(screen.getByRole("link", { name: "Informações" })).toHaveClass(
      "active",
    );
    expect(screen.getByRole("link", { name: "Informações" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
  });

  it("fecha o painel ao clicar em Mapa apenas quando algum painel está aberto", () => {
    const onCloseClosed = vi.fn();
    const { unmount } = renderNav("/", { onCloseSheet: onCloseClosed });
    fireEvent.click(screen.getByRole("link", { name: "Mapa" }));
    expect(onCloseClosed).not.toHaveBeenCalled();
    unmount();

    const onCloseInfo = vi.fn();
    const { unmount: unmountInfo } = renderNav("/informacoes", {
      isInfoSheetOpen: true,
      onCloseSheet: onCloseInfo,
    });
    fireEvent.click(screen.getByRole("link", { name: "Mapa" }));
    expect(onCloseInfo).toHaveBeenCalledOnce();
    unmountInfo();

    const onCloseLocations = vi.fn();
    renderNav("/locais", {
      isLocationsOpen: true,
      onCloseSheet: onCloseLocations,
    });
    fireEvent.click(screen.getByRole("link", { name: "Mapa" }));
    expect(onCloseLocations).toHaveBeenCalledOnce();
  });
});
