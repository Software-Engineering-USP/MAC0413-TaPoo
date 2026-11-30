import { beforeEach, describe, expect, it, vi } from "vitest";

const { createRoot, render, RouterProvider } = vi.hoisted(() => ({
  createRoot: vi.fn(),
  render: vi.fn(),
  RouterProvider: () => null,
}));

vi.mock("react-dom/client", () => ({ createRoot }));
vi.mock("react-router/dom", () => ({ RouterProvider }));
vi.mock("./router.jsx", () => ({ default: { name: "router" } }));

describe("entrada do frontend", () => {
  beforeEach(() => {
    vi.resetModules();
    createRoot.mockReturnValue({ render });
    createRoot.mockClear();
    render.mockClear();
    document.body.innerHTML = '<div id="root"></div>';
  });

  it("monta a aplicação no elemento root com RouterProvider", async () => {
    await import("./main.jsx");
    expect(createRoot).toHaveBeenCalledWith(document.getElementById("root"));
    expect(render).toHaveBeenCalledOnce();
    expect(render.mock.calls[0][0].props.children.type).toBe(RouterProvider);
    expect(render.mock.calls[0][0].props.children.props.router).toEqual({
      name: "router",
    });
  });
});
