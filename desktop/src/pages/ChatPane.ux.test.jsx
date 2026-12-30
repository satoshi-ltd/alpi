import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { invoke } from "@tauri-apps/api/core";

vi.mock("../lib/clipboard.js", () => ({ copyText: vi.fn(async () => true) }));

import ChatPane from "./ChatPane.jsx";
import { NotificationProvider } from "../primitives/Notification.jsx";
import { copyText } from "../lib/clipboard.js";

globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
globalThis.Element.prototype.scrollTo ??= () => {};

beforeEach(() => {
  vi.useRealTimers();
  invoke.mockImplementation(async () => null);
  copyText.mockClear();
  copyText.mockImplementation(async () => true);
});

const profile = { name: "a", model: "prov/m" };
const turns = [
  { user: "one", assistant: "first", at: 100 },
  { user: "two", assistant: "second", at: 200 },
];

function pane(props = {}) {
  return (
    <ChatPane
      view={{ kind: "profile", profile: "a", sessionId: "s1" }}
      profiles={[profile]}
      activeProfile={profile}
      sessionData={{ turns }}
      onSend={vi.fn()}
      {...props}
    />
  );
}

describe("ChatPane paused", () => {
  it("offers Resume once, on the banner, running the header action", () => {
    const onTogglePauseProfile = vi.fn();
    render(pane({ activeProfile: { ...profile, paused: true }, onTogglePauseProfile }));
    const buttons = screen.getAllByRole("button", { name: "Resume" });
    expect(buttons).toHaveLength(1);
    fireEvent.click(buttons[0]);
    expect(onTogglePauseProfile).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Profile paused")).toBeNull();
  });

  it("offers no Resume when the viewer cannot toggle the pause", () => {
    render(pane({ activeProfile: { ...profile, paused: true } }));
    expect(screen.queryByRole("button", { name: "Resume" })).toBeNull();
  });
});

describe("ChatPane copy feedback", () => {
  it("flips the button label in place for 1.5 s instead of raising a toast", async () => {
    vi.useFakeTimers();
    render(pane());
    const buttons = screen.getAllByLabelText("Copy response");
    await act(async () => { fireEvent.click(buttons[0]); });
    expect(copyText).toHaveBeenCalledWith("first");
    expect(screen.getAllByLabelText("Copied")).toHaveLength(1);
    expect(screen.queryByText("Message copied")).toBeNull();
    await act(async () => { vi.advanceTimersByTime(1600); });
    expect(screen.queryByLabelText("Copied")).toBeNull();
    expect(screen.getAllByLabelText("Copy response")).toHaveLength(2);
  });

  it("keeps the label and raises an error toast when the copy fails", async () => {
    copyText.mockImplementation(async () => false);
    render(<NotificationProvider>{pane()}</NotificationProvider>);
    await act(async () => { fireEvent.click(screen.getAllByLabelText("Copy response")[0]); });
    expect(screen.queryByLabelText("Copied")).toBeNull();
    expect(await screen.findByText("Couldn’t copy")).toBeInTheDocument();
  });
});

describe("ChatPane answer with a warning", () => {
  const pendingTurn = {
    requestId: "r1", profile: "a", sessionId: "s1", user: "Pause the job",
    assistantPreview: "I **paused** the job.\n\nThe other schedules are active.",
    error: "The final turn was not saved. Check completed actions before retrying.", ended: true,
  };

  it("copies only the answer on demand and keeps the full warning", async () => {
    const onSend = vi.fn();
    const onRetryMessage = vi.fn();
    render(pane({ pendingTurn, onSend, onRetryMessage }));
    const action = screen.getByRole("button", { name: "Copy answer" });
    expect(copyText).not.toHaveBeenCalled();
    await act(async () => { fireEvent.click(action); });
    expect(copyText).toHaveBeenCalledExactlyOnceWith(pendingTurn.assistantPreview);
    expect(action).toHaveAccessibleName("Copied");
    expect(screen.getByRole("alert")).toHaveTextContent(pendingTurn.error);
    expect(onSend).not.toHaveBeenCalled();
    expect(onRetryMessage).not.toHaveBeenCalled();
  });

  it("keeps the action and warning if the clipboard refuses a finished reply during refresh", async () => {
    copyText.mockResolvedValueOnce(false);
    render(<NotificationProvider>{pane({ pendingTurn: { ...pendingTurn, ended: false, settling: true } })}</NotificationProvider>);
    const action = screen.getByRole("button", { name: "Copy answer" });
    await act(async () => { fireEvent.click(action); });
    expect(screen.getByRole("region", { name: "Notifications" })).toHaveTextContent("Couldn’t copy");
    expect(screen.getByText(pendingTurn.error)).toBeInTheDocument();
    expect(action).toHaveAccessibleName("Copy answer");
  });

  it.each([{ ended: false }, { error: null }, { assistantPreview: "  \n " }, { assistantPreview: "" }])(
    "omits Copy answer without a finished answer and warning %o", (overrides) => {
      render(pane({ pendingTurn: { ...pendingTurn, ...overrides } }));
      expect(screen.queryByRole("button", { name: "Copy answer" })).toBeNull();
      if (overrides.error !== null) expect(screen.getByText(pendingTurn.error)).toBeInTheDocument();
    },
  );
});

describe("ChatPane actions at rest", () => {
  it("shows the last turn's actions at rest and leaves earlier turns on hover", () => {
    render(pane());
    const rest = (el) => el.closest("[class*='footActions']").className.includes("footActionsRest");
    const copies = screen.getAllByLabelText("Copy response");
    expect(rest(copies[0])).toBe(false);
    expect(rest(copies[1])).toBe(true);
  });
});
