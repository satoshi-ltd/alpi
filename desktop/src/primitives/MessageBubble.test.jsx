import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { LIFTS } from "../../../common/lift.mjs";
import MessageBubble from "./MessageBubble.jsx";

const bubble = (container) => container.querySelector("div > div:nth-of-type(1)");
const styled = (container) => [...container.querySelectorAll("div")].find((el) => el.style.maxWidth);

describe("MessageBubble tint", () => {
  it("hands the stylesheet the speaker's accent and its lift, and sets no background itself", () => {
    const { container } = render(<MessageBubble tint="#3899e2">hi</MessageBubble>);
    const el = styled(container);
    expect(el.style.getPropertyValue("--c")).toBe("#3899e2");
    expect(el.style.getPropertyValue("--c-lift")).toBe(LIFTS["#3899e2"]);
    expect(el.style.background).toBe("");
  });

  it("keeps today's mix for a colour that is not a hex", () => {
    const { container } = render(<MessageBubble tint="var(--accent)">hi</MessageBubble>);
    const el = styled(container);
    expect(el.style.getPropertyValue("--tint-space")).toBe("srgb");
    expect(el.style.getPropertyValue("--t11")).toBe("11%");
  });

  it("is a plain fill bubble with no tint", () => {
    const { container } = render(<MessageBubble>hi</MessageBubble>);
    const el = styled(container);
    expect(el.style.background).toBe("var(--fill)");
    expect(el.style.getPropertyValue("--c")).toBe("");
    expect(bubble(container)).not.toBeNull();
  });
});
