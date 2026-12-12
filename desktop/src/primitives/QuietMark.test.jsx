import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MARK_SIZES } from "../../../common/agentMarks.mjs";
import { QUIET } from "../../../common/quietMarks.mjs";
import QuietMark from "./QuietMark.jsx";

describe("QuietMark", () => {
  it.each(Object.keys(QUIET).filter((kind) => !QUIET[kind].own))("draws Twin %s at hero size", (kind) => {
    const { container } = render(<QuietMark kind={kind} />);
    const mark = container.querySelector("[data-shape]");
    expect(mark).toHaveAttribute("data-shape", "twin");
    expect(mark).toHaveAttribute("data-state", QUIET[kind].state);
    expect(mark.style.width).toBe(`${MARK_SIZES.hero}px`);
  });

  it("draws the owner's own mark on the page that belongs to it", () => {
    const { container } = render(<QuietMark kind="schedule" owner={{ name: "scout", shape: "arch", accent: "#f05940" }} />);
    const mark = container.querySelector("[data-shape]");
    expect(mark).toHaveAttribute("data-shape", "arch");
    expect(mark).toHaveAttribute("data-state", "idle");
  });
});
