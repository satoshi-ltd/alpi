import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import PipelineStages, { PipelinePlaceholder } from "./PipelineStages.jsx";

afterEach(cleanup);

const CHIPS = [
  { slug: "setup", owner: null, state: "completed" },
  { slug: "qa", owner: "lens", state: "current", assignee: "lingua" },
  { slug: "ship", owner: null, state: "pending" },
];

describe("the pipeline strip's separators", () => {
  it("separates phases with the icon set's chevron, grouped with the chip before it, and keeps → for a hand-off", () => {
    const { container } = render(<PipelineStages chips={CHIPS} />);
    const chevrons = [...container.querySelectorAll('svg[data-icon="chevron-right"]')];
    expect(chevrons).toHaveLength(2);
    expect(chevrons.map((c) => c.parentElement.querySelector("[data-phase]").dataset.phase)).toEqual(["setup", "qa"]);
    expect(container.querySelector('[data-phase="ship"]').parentElement.querySelector("svg[data-icon]")).toBeNull();
    expect(container.textContent.match(/→/g)).toHaveLength(1);
    expect(container.querySelector('[data-phase="qa"]').textContent).toContain("→");
  });

  it("draws the loading skeleton with the same chevrons", () => {
    const { container } = render(<PipelinePlaceholder count={3} label="Loading the pipeline" />);
    expect(container.querySelectorAll('svg[data-icon="chevron-right"]')).toHaveLength(2);
    expect(container.textContent).not.toMatch(/[→›]/);
  });

  it("keeps the chevron out of the accessibility tree and the labels as they are", () => {
    const { container } = render(<PipelineStages chips={CHIPS} />);
    for (const svg of container.querySelectorAll('svg[data-icon="chevron-right"]')) expect(svg.getAttribute("aria-hidden")).toBe("true");
    expect(container.querySelector('[data-phase="qa"]').getAttribute("title")).toBe("#qa · @lens → @lingua · running");
  });
});
