import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import SendButton, { foregroundOn } from "./SendButton.jsx";

describe("SendButton", () => {
  it.each([["send"], ["stop"]])("%s is the round 40 px button at the end of the composer pill", (variant) => {
    render(<SendButton variant={variant} canSend />);
    const btn = screen.getByRole("button");
    expect(btn.style.width).toBe("var(--ctl-40)");
    expect(btn.style.height).toBe("var(--ctl-40)");
    expect(btn.style.borderRadius).toBe("var(--r-pill)");
  });
});

describe("SendButton fold", () => {
  it("folds the arrow into the stop square and the fill eases on the pop spring", () => {
    const { container, rerender } = render(<SendButton variant="send" canSend />);
    rerender(<SendButton variant="stop" canSend />);
    expect(container.querySelector("svg").dataset.morph).toBe("arrow-up>square");
    expect(screen.getByRole("button").style.transition).toMatch(/background-color var\(--dur-pop\) var\(--spring-pop\)/);
    rerender(<SendButton variant="stop" canSend stopping />);
    expect(container.querySelector("svg").dataset.icon).toBe("spinner");
    expect(container.querySelectorAll("svg")).toHaveLength(1);
  });

  it("unfolds back to send when the turn ends", () => {
    const { container, rerender } = render(<SendButton variant="stop" canSend />);
    rerender(<SendButton variant="send" canSend />);
    expect(container.querySelector("svg").dataset.morph).toBe("square>arrow-up");
  });
});

describe("SendButton foreground", () => {
  const colourOf = (props) => {
    render(<SendButton canSend {...props} />);
    return screen.getByRole("button").style.color;
  };

  it.each([["#d4e157"], ["#f0b447"]])("reads ink on the light profile colour %s", (accent) => {
    expect(colourOf({ accent })).toBe("rgb(20, 17, 12)");
  });

  it("keeps white on a dark profile colour", () => {
    expect(colourOf({ accent: "#2b4c9a" })).toBe("rgb(255, 255, 255)");
  });

  it.each([[{}], [{ variant: "stop" }], [{ accent: "var(--accent)" }]])("paints the pane ground on a theme-ink fill %j", (props) => {
    expect(colourOf(props)).toBe("var(--bg-pane)");
  });

  it("dims the icon while there is nothing to send", () => {
    expect(colourOf({ canSend: false, accent: "#2b4c9a" })).toBe("var(--ink-3)");
  });

  it("picks the higher-contrast foreground", () => {
    expect(foregroundOn("#ffffff")).toBe("#14110c");
    expect(foregroundOn("#000000")).toBe("#ffffff");
  });
});
