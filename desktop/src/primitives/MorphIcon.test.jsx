import { act, render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ICONS } from "../../../common/iconPaths.mjs";
import { MORPHS, canonicalIcon, iconElements, morphFor } from "../../../common/iconMorphs.mjs";
import Icon from "./Icon.jsx";
import MorphIcon from "./MorphIcon.jsx";

const animationEnd = (el) => act(() => {
  for (const type of ["animationend", "webkitAnimationEnd"]) el.dispatchEvent(new Event(type, { bubbles: true }));
});
const shapesOf = (svg) => [...svg.querySelectorAll("path, rect, circle, line")].map((el) => el.outerHTML.replace(/ class="[^"]*"| style="[^"]*"/g, ""));

describe("iconMorphs", () => {
  it("names only shipped glyphs and draws only existing parts", () => {
    for (const [key, spec] of Object.entries(MORPHS)) {
      const [a, b] = key.split(">");
      expect(ICONS[a], a).toBeTruthy();
      expect(ICONS[b], b).toBeTruthy();
      for (const i of Object.keys(spec.draw ?? {})) expect(iconElements(b)[Number(i)], key).toBeTruthy();
    }
  });

  it("resolves aliases and falls back to a plain cross-scale", () => {
    expect(canonicalIcon("stop")).toBe("square");
    expect(morphFor("send", "stop").leaveRotate).toBe(35);
    expect(morphFor("send", "stop").leaveScale).toBe(0.7);
    expect(morphFor("check", "copy")).toMatchObject({ leaveScale: 0.8, enterScale: 0.8, draw: {} });
  });
});

describe("MorphIcon", () => {
  it.each([["copy"], ["pin-off"], ["sun-moon"], ["square"]])("draws exactly the shipped %s glyph at rest", (name) => {
    const morph = render(<MorphIcon name={name} size="md" />).container.querySelector("svg");
    const plain = render(<Icon name={name} size="md" />).container.querySelector("svg");
    expect(shapesOf(morph)).toEqual(shapesOf(plain));
    expect(morph.getAttribute("stroke-width")).toBe(plain.getAttribute("stroke-width"));
    expect(morph.dataset.morph).toBeUndefined();
  });

  it("keeps the old glyph leaving while the next one draws in, then settles on the shipped glyph", () => {
    const { container, rerender } = render(<MorphIcon name="copy" />);
    rerender(<MorphIcon name="check" />);
    const svg = container.querySelector("svg");
    expect(svg.dataset.morph).toBe("copy>check");
    expect(svg.querySelectorAll("rect")).toHaveLength(1);
    const check = svg.querySelector('path[d="M20 6 9 17l-5-5"]');
    expect(check.style.strokeDasharray).toBe("22.63");
    animationEnd(svg);
    expect(svg.dataset.morph).toBeUndefined();
    expect(shapesOf(svg)).toEqual(shapesOf(render(<Icon name="check" />).container.querySelector("svg")));
  });

  it("turns send into stop on the pop spring", () => {
    const { container, rerender } = render(<MorphIcon name="send" size="md" />);
    rerender(<MorphIcon name="stop" size="md" />);
    const svg = container.querySelector("svg");
    expect(svg.dataset.morph).toBe("arrow-up>square");
    expect(svg.style.getPropertyValue("--morph-ease")).toBe("var(--spring-pop)");
    expect(svg.querySelector("g").style.getPropertyValue("--r")).toBe("35deg");
  });

  it("spins the loader inside its morph", () => {
    const { container, rerender } = render(<MorphIcon name="volume-2" />);
    rerender(<MorphIcon name="spinner" />);
    const spinning = container.querySelectorAll("g g");
    expect(spinning).toHaveLength(1);
    expect(spinning[0].querySelector("circle").getAttribute("stroke-dasharray")).toBe("33 57");
  });

  it("restarts cleanly when the state changes again mid-morph", () => {
    const { container, rerender } = render(<MorphIcon name="sun" />);
    rerender(<MorphIcon name="moon" />);
    rerender(<MorphIcon name="sun-moon" />);
    const svg = container.querySelector("svg");
    expect(svg.dataset.morph).toBe("moon>sun-moon");
    animationEnd(svg);
    expect(svg.dataset.morph).toBeUndefined();
  });
});
