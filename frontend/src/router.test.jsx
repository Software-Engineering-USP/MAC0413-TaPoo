import { beforeEach, describe, expect, it, vi } from "vitest";

const { createBrowserRouter, Navigate } = vi.hoisted(() => ({
  createBrowserRouter: vi.fn((routes) => routes),
  Navigate: () => null,
}));

vi.mock("react-router", () => ({ createBrowserRouter, Navigate }));
vi.mock("./App", () => ({ default: () => null }));
vi.mock("./routes/DashboardRoute", () => ({ default: () => null }));
vi.mock("./routes/SavedPlacesRoute", () => ({ default: () => null }));
vi.mock("./routes/StationDetailRoute", () => ({ default: () => null }));

describe("configuração de rotas", () => {
  beforeEach(() => {
    vi.resetModules();
    createBrowserRouter.mockClear();
  });

  it("configura as rotas da aplicação e redireciona caminhos desconhecidos", async () => {
    const { default: routes } = await import("./router.jsx");
    expect(createBrowserRouter).toHaveBeenCalledOnce();
    expect(routes[0].path).toBe("/");
    expect(routes[0].children.map((route) => route.path ?? "index")).toEqual([
      "index",
      "informacoes",
      "locais",
      "estacoes/:codigo",
      "*",
    ]);
    expect(routes[0].children.at(-1).element.type).toBe(Navigate);
    expect(routes[0].children.at(-1).element.props).toEqual({
      to: "/",
      replace: true,
    });
  });
});
