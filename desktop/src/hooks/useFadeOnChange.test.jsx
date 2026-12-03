import { render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import useFadeOnChange from "./useFadeOnChange.js";

function Pane({ k }) {
  const ref = useFadeOnChange(k);
  return <div ref={ref} data-testid="pane" />;
}

describe("useFadeOnChange", () => {
  afterEach(() => vi.restoreAllMocks());

  const setup = (reduce = false) => {
    window.matchMedia = vi.fn(() => ({ matches: reduce, addEventListener() {}, removeEventListener() {} }));
    const animate = vi.fn();
    Element.prototype.animate = animate;
    return animate;
  };

  it("fades the conversation up when the profile changes, never on first paint", () => {
    const animate = setup();
    const { rerender } = render(<Pane k="local/doc" />);
    expect(animate).not.toHaveBeenCalled();
    rerender(<Pane k="local/doc" />);
    expect(animate).not.toHaveBeenCalled();
    rerender(<Pane k="local/lingo" />);
    expect(animate).toHaveBeenCalledTimes(1);
    const [frames, opts] = animate.mock.calls[0];
    expect(frames).toEqual([{ opacity: 0.6 }, { opacity: 1 }]);
    expect(opts.easing).toMatch(/^linear\(/);
  });

  it("keeps the cut under reduce motion", () => {
    const animate = setup(true);
    const { rerender } = render(<Pane k="a" />);
    rerender(<Pane k="b" />);
    expect(animate).not.toHaveBeenCalled();
  });
});
