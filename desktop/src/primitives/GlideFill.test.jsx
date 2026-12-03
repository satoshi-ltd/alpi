import { act, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import GlideFill from "./GlideFill.jsx";

const ROW_H = 36;

function List({ selected }) {
  return (
    <div data-testid="group">
      <GlideFill />
      {["abby", "doc", "lingo"].map((n) => (
        <button key={n} data-row={n} aria-current={n === selected ? "page" : undefined}>{n}</button>
      ))}
    </div>
  );
}

const rectFor = (el) => {
  const i = ["abby", "doc", "lingo"].indexOf(el.dataset?.row);
  return i < 0 ? { top: 0, left: 0, width: 200, height: 300 } : { top: i * 40, left: 8, width: 184, height: ROW_H };
};

describe("layoutBox", () => {
  it("counts the borders of positioned ancestors between the item and its group", async () => {
    const { layoutBox } = await import("../lib/layoutBox.js");
    const root = { offsetTop: 100, offsetLeft: 10, clientTop: 1, clientLeft: 1, offsetParent: null };
    const mid = { offsetTop: 20, offsetLeft: 4, clientTop: 2, clientLeft: 2, offsetParent: root };
    const el = { offsetTop: 5, offsetLeft: 3, clientTop: 9, clientLeft: 9, offsetWidth: 50, offsetHeight: 30, offsetParent: mid };
    expect(layoutBox(el, root)).toEqual({ top: 27, left: 9, width: 50, height: 30 });
  });
});

describe("GlideFill", () => {
  afterEach(() => vi.restoreAllMocks());

  const mount = (selected) => {
    const box = (key) => vi.spyOn(HTMLElement.prototype, key, "get").mockImplementation(function get() {
      const r = rectFor(this);
      return { offsetTop: r.top, offsetLeft: r.left, offsetWidth: r.width, offsetHeight: r.height }[key];
    });
    for (const key of ["offsetTop", "offsetLeft", "offsetWidth", "offsetHeight"]) box(key);
    vi.spyOn(HTMLElement.prototype, "offsetParent", "get").mockImplementation(function get() { return this.dataset?.row ? this.parentElement : null; });
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(() => ({ top: 999, left: 999, width: 1, height: 1 }));
    return render(<List selected={selected} />);
  };
  const fillOf = (c) => c.querySelector("[data-glide-fill]");
  const flush = () => act(() => Promise.resolve());

  it("measures layout boxes, never the transformed box of a row still moving or a dialog still scaling", () => {
    const { container } = mount("doc");
    expect(fillOf(container).style.transform).toBe("translate(8px, 40px)");
    expect(fillOf(container).style.width).toBe("184px");
  });

  it("sits under the selected row without travelling on first paint", () => {
    const { container } = mount("abby");
    const fill = fillOf(container);
    expect(fill.style.transform).toBe("translate(8px, 0px)");
    expect(fill.style.height).toBe(`${ROW_H}px`);
    expect(fill.dataset.jump).toBe("true");
    expect(container.querySelector('[data-row="abby"]').hasAttribute("data-glide-on")).toBe(true);
    expect(container.querySelector('[data-testid="group"]').hasAttribute("data-glide-group")).toBe(true);
  });

  it("travels to the new row and stretches on the way", async () => {
    const { container, rerender } = mount("abby");
    rerender(<List selected="lingo" />);
    await flush();
    const fill = fillOf(container);
    expect(fill.style.transform).toBe("translate(8px, 80px)");
    expect(fill.dataset.jump).toBeUndefined();
    expect(fill.firstChild.className).toMatch(/stretch/);
    expect(fill.firstChild.dataset.axis).toBe("y");
    expect(container.querySelector('[data-row="abby"]').hasAttribute("data-glide-on")).toBe(false);
    expect(container.querySelector('[data-row="lingo"]').hasAttribute("data-glide-on")).toBe(true);
  });

  it("glides to the next row without stretching, so stepping through a list stays calm", async () => {
    const { container, rerender } = mount("abby");
    rerender(<List selected="doc" />);
    await flush();
    const fill = fillOf(container);
    expect(fill.style.transform).toBe("translate(8px, 40px)");
    expect(fill.firstChild.className).not.toMatch(/stretch/);
  });

  it("stretches sideways for a sideways move", () => {
    const css = readFileSync(join(import.meta.dirname, "GlideFill.module.css"), "utf8");
    expect(css).toMatch(/\.stretch\[data-axis="x"\] \{\s*animation-name: stretch-x;/);
    expect(css).toMatch(/@keyframes stretch-x \{\s*35% \{\s*transform: scaleX\(1\.04\);/);
  });

  it("hides when nothing is selected and jumps when a selection returns", async () => {
    const { container, rerender } = mount("doc");
    rerender(<List selected={null} />);
    await flush();
    expect(fillOf(container).style.opacity).toBe("0");
    rerender(<List selected="lingo" />);
    await flush();
    expect(fillOf(container).style.opacity).toBe("1");
    expect(fillOf(container).dataset.jump).toBe("true");
  });

  it("clears the selected item's own fill only inside a glide group", () => {
    const css = readFileSync(join(import.meta.dirname, "../styles/design-system.css"), "utf8");
    expect(css).toMatch(/\[data-glide-group\] \[data-glide-on\],\s*\[data-glide-group\] \[data-glide-on\]:hover \{\s*background-color: transparent !important;/);
  });
});
