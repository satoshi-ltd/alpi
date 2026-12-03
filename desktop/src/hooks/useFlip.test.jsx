import { act, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import useFlip from "./useFlip.js";

const ROW = 44;

function List({ order }) {
  const ref = useFlip();
  return (
    <div ref={ref}>
      {order.map((n) => <div key={n} data-flip={n}>{n}</div>)}
    </div>
  );
}

describe("useFlip", () => {
  let animate;
  beforeEach(() => {
    window.matchMedia = vi.fn(() => ({ matches: false, addEventListener() {}, removeEventListener() {} }));
    animate = vi.fn();
    Element.prototype.animate = animate;
    vi.spyOn(HTMLElement.prototype, "offsetTop", "get").mockImplementation(function get() {
      if (!this.getAttribute?.("data-flip")) return 0;
      return [...this.parentElement.children].indexOf(this) * ROW;
    });
    vi.spyOn(HTMLElement.prototype, "offsetParent", "get").mockImplementation(function get() { return this.getAttribute?.("data-flip") ? this.parentElement : null; });
  });
  afterEach(() => vi.restoreAllMocks());

  const calls = () => Object.fromEntries(animate.mock.contexts.map((el, i) => [el.getAttribute("data-flip"), animate.mock.calls[i][0]]));

  it("plays each row from where it was to where it lands", () => {
    const { rerender } = render(<List order={["upgrade", "alpha", "release"]} />);
    expect(animate).not.toHaveBeenCalled();
    rerender(<List order={["release", "upgrade", "alpha"]} />);
    const c = calls();
    expect(c.release[0].transform).toBe(`translate(0px, ${2 * ROW}px)`);
    expect(c.upgrade[0].transform).toBe(`translate(0px, ${-ROW}px)`);
    expect(c.alpha[0].transform).toBe(`translate(0px, ${-ROW}px)`);
    expect(c.release[1].transform).toBe("none");
  });

  it("fades a new row in and leaves rows that did not move alone", () => {
    const { rerender } = render(<List order={["a", "b"]} />);
    rerender(<List order={["a", "b", "c"]} />);
    const c = calls();
    expect(Object.keys(c)).toEqual(["c"]);
    expect(c.c[0].opacity).toBe(0);
  });

  it("holds still while the user is scrolling the list", () => {
    const { rerender } = render(<List order={["a", "b"]} />);
    act(() => { document.dispatchEvent(new Event("scroll")); });
    rerender(<List order={["b", "a"]} />);
    expect(animate).not.toHaveBeenCalled();
  });

  it("still reflows while another pane scrolls, like a streaming chat", () => {
    const other = document.createElement("div");
    document.body.appendChild(other);
    const { rerender } = render(<List order={["a", "b"]} />);
    act(() => { other.dispatchEvent(new Event("scroll")); });
    rerender(<List order={["b", "a"]} />);
    expect(animate).toHaveBeenCalled();
    other.remove();
  });

  it("refreshes its baseline after a render that moved rows without reordering them", () => {
    const frames = [];
    vi.stubGlobal("requestAnimationFrame", (fn) => { frames.push(fn); return frames.length; });
    vi.stubGlobal("cancelAnimationFrame", () => {});
    const grown = { on: false };
    vi.spyOn(HTMLElement.prototype, "offsetTop", "get").mockImplementation(function get() {
      if (!this.getAttribute?.("data-flip")) return 0;
      const i = [...this.parentElement.children].indexOf(this);
      return i * ROW + (grown.on && i > 0 ? 20 : 0);
    });
    const { rerender } = render(<List order={["a", "b", "c"]} />);
    grown.on = true;
    rerender(<List order={["a", "b", "c"]} />);
    act(() => frames.splice(0).forEach((fn) => fn()));
    rerender(<List order={["a", "c", "b"]} />);
    const c = calls();
    expect(c.a).toBeUndefined();
    expect(c.b[0].transform).toBe(`translate(0px, ${-ROW}px)`);
    expect(c.c[0].transform).toBe(`translate(0px, ${ROW}px)`);
    vi.unstubAllGlobals();
  });

  it("reads no layout on a render that leaves the order alone", () => {
    const { rerender } = render(<List order={["a", "b"]} />);
    const reads = vi.spyOn(HTMLElement.prototype, "offsetWidth", "get");
    rerender(<List order={["a", "b"]} />);
    expect(reads).not.toHaveBeenCalled();
    expect(animate).not.toHaveBeenCalled();
  });

  it("keeps the jump under reduce motion", () => {
    window.matchMedia = vi.fn(() => ({ matches: true }));
    const { rerender } = render(<List order={["a", "b"]} />);
    rerender(<List order={["b", "a"]} />);
    expect(animate).not.toHaveBeenCalled();
  });
});
