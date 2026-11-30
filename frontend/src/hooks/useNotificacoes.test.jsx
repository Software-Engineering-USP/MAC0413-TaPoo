import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const places = [{ name: "Casa", center: [-23.5, -46.6], zoom: 15 }];

async function importarHook(notificationMock) {
  vi.resetModules();
  if (notificationMock) {
    vi.stubGlobal("Notification", notificationMock);
  }
  const mod = await import("./useNotificacoes");
  return mod.default;
}

describe("useNotificacoes", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("solicita permissão, dispara notificação para Alerta e evita duplicatas", async () => {
    const instances = [];
    const NotificationMock = vi.fn(function (title, options) {
      instances.push({ title, options });
    });
    NotificationMock.permission = "default";
    NotificationMock.requestPermission = vi.fn().mockResolvedValue("granted");

    const useNotificacoes = await importarHook(NotificationMock);
    const alerta = {
      "-23.5,-46.6": {
        estado: "ok",
        severidade: "ALERTA",
        rotulo: "Alerta",
        estacoes: 2,
      },
    };

    const { result, rerender } = renderHook(
      ({ situacoes }) => useNotificacoes(places, situacoes),
      { initialProps: { situacoes: alerta } },
    );

    expect(result.current.ligadas).toBe(false);
    await act(async () => {
      await result.current.alternar();
    });

    expect(NotificationMock.requestPermission).toHaveBeenCalledOnce();
    expect(result.current.ligadas).toBe(true);
    expect(instances).toHaveLength(1);
    expect(instances[0].title).toBe("Alerta: Casa");

    // Re-rendering with same severity should not notify again
    rerender({ situacoes: { ...alerta } });
    expect(instances).toHaveLength(1);

    // Worsening to EMERGENCIA triggers a new notification
    rerender({
      situacoes: {
        "-23.5,-46.6": {
          estado: "ok",
          severidade: "EMERGENCIA",
          rotulo: "Emergência",
          estacoes: 2,
        },
      },
    });
    expect(instances).toHaveLength(2);
    expect(instances[1].title).toBe("Emergência: Casa");

    // Toggling off disables notifications
    await act(async () => {
      await result.current.alternar();
    });
    expect(result.current.ligadas).toBe(false);
  });

  it("ignora severidade abaixo de Alerta, JSON inválido e permissão negada", async () => {
    localStorage.setItem("aquaWatchNotificacoesAtivas", "{invalid");
    const NotificationMock = vi.fn();
    NotificationMock.permission = "denied";
    NotificationMock.requestPermission = vi.fn();

    const useNotificacoes = await importarHook(NotificationMock);
    const { result } = renderHook(() =>
      useNotificacoes(places, {
        "-23.5,-46.6": {
          estado: "ok",
          severidade: "NORMAL",
          rotulo: "Normal",
          estacoes: 1,
        },
      }),
    );

    await act(async () => {
      await result.current.alternar();
    });

    expect(NotificationMock.requestPermission).not.toHaveBeenCalled();
    expect(result.current.ligadas).toBe(false);
    expect(NotificationMock).not.toHaveBeenCalled();
  });
});
