import { act, render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import Swap, { swapDir } from "./Swap.jsx";
import { RollingCount } from "./RollingCount.jsx";
import ConnPill from "./ConnPill.jsx";

const end = (el) => act(() => {
  for (const type of ["animationend", "webkitAnimationEnd"]) el.dispatchEvent(new Event(type, { bubbles: true }));
});

describe("Swap", () => {
  it("cuts nothing on first paint and when the content changes without a new key", () => {
    const { container, rerender } = render(<Swap k="a">connecting…</Swap>);
    expect(container.querySelector("[data-swap]")).toBeNull();
    rerender(<Swap k="a">connecting… (2)</Swap>);
    expect(container.querySelector("[data-swap]")).toBeNull();
    expect(container.textContent).toBe("connecting… (2)");
  });

  it("keeps the old value leaving in the same cell while the new one settles, then only the new one", () => {
    const { container, rerender } = render(<Swap k="probing">connecting…</Swap>);
    rerender(<Swap k="online">casa.local</Swap>);
    const [out, inn] = container.querySelector("[data-swap]").children;
    expect(out.getAttribute("aria-hidden")).toBe("true");
    expect(out.textContent).toBe("connecting…");
    expect(inn.textContent).toBe("casa.local");
    end(out);
    expect(container.querySelector("[data-swap]")).not.toBeNull();
    end(inn);
    expect(container.querySelector("[data-swap]")).toBeNull();
    expect(container.textContent).toBe("casa.local");
  });

  it("drifts a few pixels on the surface spring, never growing or bouncing", () => {
    const css = readFileSync(join(import.meta.dirname, "Swap.module.css"), "utf8");
    expect(css).toMatch(/var\(--spring-surface\)/);
    expect(css).not.toMatch(/--spring-pop/);
    for (const [, k] of css.matchAll(/scale\(([\d.]+)\)/g)) expect(Number(k)).toBeLessThanOrEqual(1);
    for (const [, px] of css.matchAll(/\* (-?\d+)px/g)) expect(Math.abs(Number(px))).toBeLessThanOrEqual(4);
  });
});

describe("Swap in tight rows", () => {
  it("lets a long status end in an ellipsis instead of clipping mid-glyph", () => {
    const css = readFileSync(join(import.meta.dirname, "Swap.module.css"), "utf8");
    expect(css).toMatch(/\.swap \{[^}]*min-width: 0;[^}]*max-width: 100%/);
    expect(css).toMatch(/\.rest,\s*\.in,\s*\.out \{[^}]*overflow: hidden;[^}]*text-overflow: ellipsis;[^}]*white-space: nowrap/);
  });
});

describe("RollingCount", () => {
  it("does not roll when the shown text stays the same, as 99+ to 99+", () => {
    const { container, rerender } = render(<RollingCount n={120} k="99+">99+</RollingCount>);
    rerender(<RollingCount n={130} k="99+">99+</RollingCount>);
    expect(container.querySelector("[data-swap]")).toBeNull();
  });

  it("rolls up when the count grows and down when it shrinks", () => {
    expect(swapDir(2, 3)).toBe(1);
    expect(swapDir(3, 2)).toBe(-1);
    const { container, rerender } = render(<RollingCount n={2} />);
    rerender(<RollingCount n={5} />);
    expect(container.querySelector("[data-swap]").style.getPropertyValue("--swap-dir")).toBe("1");
    end(container.querySelector("[data-swap]").lastChild);
    rerender(<RollingCount n={1} />);
    expect(container.querySelector("[data-swap]").style.getPropertyValue("--swap-dir")).toBe("-1");
  });
});

describe("ConnPill swap", () => {
  it("swaps the status line when the connection changes state", () => {
    const { container, rerender } = render(<ConnPill name="casa" host="casa.local" status="probing" />);
    rerender(<ConnPill name="casa" host="casa.local" status="online" />);
    const swap = container.querySelector("[data-swap]");
    expect(swap.firstChild.textContent).toBe("connecting…");
    expect(swap.lastChild.textContent).toBe("casa.local");
  });
});
