import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Sidebar from "./Sidebar";

function renderSidebar(props = {}) {
  return render(
    <Sidebar
      onOpenAbout={vi.fn()}
      savedPlaces={[]}
      situacoes={{}}
      onSavePlace={vi.fn()}
      onSelectPlace={vi.fn()}
      onRequestRemovePlace={vi.fn()}
      onSearchSlot={vi.fn()}
      {...props}
    >
      <div>Conteúdo</div>
    </Sidebar>,
  );
}

describe("Sidebar", () => {
  it("omite o botão de notificações quando não há suporte e abre Sobre", () => {
    const onOpenAbout = vi.fn();
    renderSidebar({ onOpenAbout, notificacoes: { suportado: false } });
    expect(screen.queryByRole("button", { name: /notifica/i })).toBeNull();
    expect(
      screen.getByRole("region", { name: "Informações e alertas" }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByTitle("Informações do Sistema"));
    expect(onOpenAbout).toHaveBeenCalledOnce();
    expect(screen.getByText("Conteúdo")).toBeInTheDocument();
  });

  it("exibe os estados do botão de notificações (inativo, ativo e bloqueado)", () => {
    const alternar = vi.fn();
    const { rerender } = renderSidebar({
      notificacoes: {
        suportado: true,
        permissao: "default",
        ligadas: false,
        alternar,
      },
    });
    const inactiveBtn = screen.getByRole("button", {
      name: /Ativar notificações/,
    });
    expect(inactiveBtn).toHaveAttribute("aria-pressed", "false");
    expect(inactiveBtn).toHaveAttribute(
      "data-notification-state",
      "inactive",
    );
    fireEvent.click(inactiveBtn);
    expect(alternar).toHaveBeenCalledOnce();

    rerender(
      <Sidebar
        onOpenAbout={vi.fn()}
        savedPlaces={[]}
        situacoes={{}}
        onSavePlace={vi.fn()}
        onSelectPlace={vi.fn()}
        onRequestRemovePlace={vi.fn()}
        onSearchSlot={vi.fn()}
        notificacoes={{
          suportado: true,
          permissao: "granted",
          ligadas: true,
          alternar,
        }}
      >
        <div>Conteúdo</div>
      </Sidebar>,
    );
    const activeBtn = screen.getByRole("button", {
      name: /Notificações ativas/,
    });
    expect(activeBtn).toHaveAttribute("aria-pressed", "true");
    expect(activeBtn).toHaveAttribute("data-notification-state", "active");

    rerender(
      <Sidebar
        onOpenAbout={vi.fn()}
        savedPlaces={[]}
        situacoes={{}}
        onSavePlace={vi.fn()}
        onSelectPlace={vi.fn()}
        onRequestRemovePlace={vi.fn()}
        onSearchSlot={vi.fn()}
        notificacoes={{
          suportado: true,
          permissao: "denied",
          ligadas: false,
          alternar,
        }}
      >
        <div>Conteúdo</div>
      </Sidebar>,
    );
    expect(
      screen.getByRole("button", { name: /Notificações bloqueadas/ }),
    ).toHaveAttribute("data-notification-state", "denied");
  });
});
