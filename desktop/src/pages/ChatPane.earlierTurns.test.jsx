import { afterEach, describe, expect, it, vi } from "vitest";
import { act, render } from "@testing-library/react";

import ChatPane from "./ChatPane.jsx";
import styles from "./ChatPane.module.css";

globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
globalThis.Element.prototype.scrollTo ??= () => {};

let scrollTop = 0;
let scrollHeight = 0;
Object.defineProperty(Element.prototype, "scrollTop", { configurable: true, get: () => scrollTop, set: () => {} });
Object.defineProperty(Element.prototype, "scrollHeight", { configurable: true, get: () => scrollHeight });
Object.defineProperty(Element.prototype, "clientHeight", { configurable: true, get: () => 800 });

afterEach(() => {
  scrollTop = 0;
  scrollHeight = 0;
});

function mount({ turnsOffset, onLoadEarlierTurns }) {
  const profile = { name: "lens", model: "x/y" };
  const turns = Array.from({ length: 60 }, (_, i) => ({ user: `q${i}`, assistant: `a${i}`, at: i }));
  const data = { id: "s1", turns, last_ctx_tokens: 0 };
  if (turnsOffset) Object.assign(data, { turnsOffset, partialTail: true, totalTurns: turnsOffset + 60 });
  return render(
    <ChatPane
      view={{ kind: "profile", profile: "lens", sessionId: "s1" }}
      profiles={[profile]}
      activeProfile={profile}
      sessionData={data}
      onSend={vi.fn()}
      onRewriteMessage={vi.fn()}
      onRetryMessage={vi.fn()}
      onLoadEarlierTurns={onLoadEarlierTurns}
    />,
  );
}

describe("ChatPane earlier turns", () => {
  it("asks for earlier turns only when the scroll nears the top of a partial session", () => {
    scrollTop = 9000;
    scrollHeight = 20000;
    const onLoadEarlierTurns = vi.fn();
    const { container } = mount({ turnsOffset: 400, onLoadEarlierTurns });
    expect(onLoadEarlierTurns).not.toHaveBeenCalled();
    const transcript = container.querySelector(`.${styles.transcript}`);
    scrollTop = 5000;
    act(() => { transcript.dispatchEvent(new Event("scroll")); });
    expect(onLoadEarlierTurns).not.toHaveBeenCalled();
    scrollTop = 300;
    act(() => { transcript.dispatchEvent(new Event("scroll")); });
    expect(onLoadEarlierTurns).toHaveBeenCalledTimes(1);
  });

  it("asks for nothing on open while a long transcript has not been scrolled yet", () => {
    scrollHeight = 20000;
    const onLoadEarlierTurns = vi.fn();
    mount({ turnsOffset: 400, onLoadEarlierTurns });
    expect(onLoadEarlierTurns).not.toHaveBeenCalled();
  });

  it("asks at once when the loaded part does not fill the view", () => {
    scrollHeight = 900;
    const onLoadEarlierTurns = vi.fn();
    mount({ turnsOffset: 400, onLoadEarlierTurns });
    expect(onLoadEarlierTurns).toHaveBeenCalledTimes(1);
  });

  it("asks for nothing when the whole session is loaded", () => {
    const onLoadEarlierTurns = vi.fn();
    const { container } = mount({ turnsOffset: 0, onLoadEarlierTurns });
    act(() => { container.querySelector(`.${styles.transcript}`).dispatchEvent(new Event("scroll")); });
    expect(onLoadEarlierTurns).not.toHaveBeenCalled();
  });
});

