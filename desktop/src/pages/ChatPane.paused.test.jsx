import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";

import ChatPane from "./ChatPane.jsx";

globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
globalThis.Element.prototype.scrollTo ??= () => {};

const sessionData = { turns: [{ user: "hi", assistant: "yo", at: 0 }], last_ctx_tokens: 0 };

function renderPane(profile, extra = {}) {
  return render(
    <ChatPane
      view={{ kind: "profile", profile: profile.name, sessionId: "s1" }}
      profiles={[profile]}
      activeProfile={profile}
      sessionData={sessionData}
      onSend={vi.fn()}
      onRewriteMessage={vi.fn()}
      onRetryMessage={vi.fn()}
      {...extra}
    />,
  );
}

describe("ChatPane — a paused profile is read-only", () => {
  it("hides Edit + Retry when the profile is paused", () => {
    renderPane({ name: "a", model: "x/y", paused: true });
    expect(screen.queryByLabelText("Edit message")).toBeNull();
    expect(screen.queryByLabelText("Retry from here")).toBeNull();
  });

  it("shows Edit + Retry when the profile is active", () => {
    renderPane({ name: "a", model: "x/y" });
    expect(screen.getByLabelText("Edit message")).toBeTruthy();
    expect(screen.getByLabelText("Retry from here")).toBeTruthy();
  });

  it("disables the composer textarea when paused", () => {
    renderPane({ name: "a", model: "x/y", paused: true });
    expect(screen.getByPlaceholderText(/Paused/)).toBeDisabled();
  });

  it("offers Resume once, in the banner, and not in the composer when paused", () => {
    const onTogglePauseProfile = vi.fn();
    renderPane({ name: "a", model: "x/y", paused: true }, { onTogglePauseProfile });
    expect(screen.getAllByRole("button", { name: "Resume" })).toHaveLength(1);
    expect(screen.queryByText("Profile paused")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Resume" }));
    expect(onTogglePauseProfile).toHaveBeenCalledTimes(1);
  });

  it("leaves the composer editable when active", () => {
    renderPane({ name: "a", model: "x/y" });
    expect(screen.getByPlaceholderText(/Message a/)).not.toBeDisabled();
  });
});

describe("ChatPane — consolidated tool module and reasoning", () => {
  it("opens the work line onto reasoning that only followed the calls, below them", () => {
    const profile = { name: "a", model: "x/y" };
    const turn = {
      at: 0,
      user: "hi",
      assistant: "answer",
      reasoned_s: 5,
      reasoning: "let me search\n\nnow read the file",
      tools: [
        { name: "knowledge", args: { action: "search", query: "x" }, tool_id: "t1", ok: true, at: 5, duration_s: 1 },
        { name: "read_file", args: { path: "p" }, tool_id: "t2", ok: true, at: 8, duration_s: 1 },
      ],
    };
    const { container } = render(
      <ChatPane
        view={{ kind: "profile", profile: profile.name, sessionId: "s1" }}
        profiles={[profile]}
        activeProfile={profile}
        sessionData={{ turns: [turn], last_ctx_tokens: 0 }}
        onSend={vi.fn()}
        onRewriteMessage={vi.fn()}
        onRetryMessage={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /^Worked for/ }));
    const text = container.textContent;
    expect(text.indexOf("read_file")).toBeGreaterThanOrEqual(0);
    expect(text.indexOf("Thought for 5s")).toBeGreaterThan(text.indexOf("read_file"));
  });

  it("puts reasoning that led the first call at the top of the process block", () => {
    const profile = { name: "a", model: "x/y" };
    const turn = {
      at: 0,
      user: "hi",
      assistant: "answer",
      reasoned_s: 5,
      reasoning: "let me search",
      tools: [
        { name: "knowledge", args: { query: "x" }, tool_id: "t1", ok: true, at: 5, duration_s: 1, reasoning: "let me search" },
        { name: "read_file", args: { path: "p" }, tool_id: "t2", ok: true, at: 8, duration_s: 1 },
      ],
    };
    const { container } = render(
      <ChatPane
        view={{ kind: "profile", profile: profile.name, sessionId: "s1" }}
        profiles={[profile]}
        activeProfile={profile}
        sessionData={{ turns: [turn], last_ctx_tokens: 0 }}
        onSend={vi.fn()}
        onRewriteMessage={vi.fn()}
        onRetryMessage={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /^Worked for/ }));
    const text = container.textContent;
    expect(text.indexOf("Thought for 5s")).toBeGreaterThanOrEqual(0);
    expect(text.indexOf("Thought for 5s")).toBeLessThan(text.indexOf("knowledge"));
    expect(text.indexOf("read_file")).toBeLessThan(text.indexOf("answer"));
  });

  it("a reloaded turn shows each stored reasoning span where it happened", () => {
    const profile = { name: "a", model: "x/y" };
    const turn = {
      at: 0,
      user: "hi",
      assistant: "answer",
      reasoned_s: 20,
      reasoning: "let me search\n\nwrap up",
      reasoning_spans: [{ seconds: 3, before_tool: 0 }, { seconds: 6, before_tool: 2 }],
      tools: [
        { name: "knowledge", args: { query: "x" }, tool_id: "t1", ok: true, at: 5, duration_s: 1, reasoning: "let me search" },
        { name: "read_file", args: { path: "p" }, tool_id: "t2", ok: true, at: 8, duration_s: 1 },
      ],
    };
    const { container } = render(
      <ChatPane
        view={{ kind: "profile", profile: profile.name, sessionId: "s1" }}
        profiles={[profile]}
        activeProfile={profile}
        sessionData={{ turns: [turn], last_ctx_tokens: 0 }}
        onSend={vi.fn()}
        onRewriteMessage={vi.fn()}
        onRetryMessage={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /^Worked for/ }));
    const text = container.textContent;
    expect(text.indexOf("Thought for 3s")).toBeLessThan(text.indexOf("knowledge"));
    expect(text.indexOf("read_file")).toBeLessThan(text.indexOf("Thought for 6s"));
    expect(text).not.toContain("Thought for 20s");
  });

  it("a running turn names its active call on the work line", () => {
    const profile = { name: "a", model: "x/y" };
    const turn = {
      user: "hi",
      tools: [
        { name: "read_file", args: { path: "a" }, tool_id: "t1", ok: true },
        { name: "terminal", args: { command: "b" }, tool_id: "t2", ok: null },
      ],
      reasoningPreview: "",
      pending: true,
    };
    render(
      <ChatPane
        view={{ kind: "profile", profile: profile.name, sessionId: "s1" }}
        profiles={[profile]}
        activeProfile={profile}
        sessionData={{ turns: [turn], last_ctx_tokens: 0, in_flight: true }}
        onSend={vi.fn()}
        onRewriteMessage={vi.fn()}
        onRetryMessage={vi.fn()}
      />,
    );
    expect(screen.getByRole("button", { name: "Working · Running b" })).toBeTruthy();
  });

  it("the work line exposes aria-expanded and toggles it", () => {
    const profile = { name: "a", model: "x/y" };
    const turn = {
      at: 0,
      user: "hi",
      assistant: "ok",
      tools: [
        { name: "terminal", args: { command: "a" }, tool_id: "t1", ok: true, at: 1, duration_s: 1 },
        { name: "terminal", args: { command: "b" }, tool_id: "t2", ok: true, at: 3, duration_s: 1 },
      ],
    };
    render(
      <ChatPane
        view={{ kind: "profile", profile: profile.name, sessionId: "s1" }}
        profiles={[profile]}
        activeProfile={profile}
        sessionData={{ turns: [turn], last_ctx_tokens: 0 }}
        onSend={vi.fn()}
        onRewriteMessage={vi.fn()}
        onRetryMessage={vi.fn()}
      />,
    );
    const btn = screen.getByRole("button", { name: /^Worked for .* · 2 steps$/ });
    expect(btn).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(btn);
    expect(btn).toHaveAttribute("aria-expanded", "true");
  });

  it("a single tool is one step behind the work line", () => {
    const profile = { name: "a", model: "x/y" };
    const turn = {
      at: 0, user: "hi", assistant: "ok",
      tools: [{ name: "read", args: { path: "a" }, tool_id: "t1", ok: true, at: 1, duration_s: 1 }],
    };
    render(
      <ChatPane
        view={{ kind: "profile", profile: profile.name, sessionId: "s1" }}
        profiles={[profile]}
        activeProfile={profile}
        sessionData={{ turns: [turn], last_ctx_tokens: 0 }}
        onSend={vi.fn()}
        onRewriteMessage={vi.fn()}
        onRetryMessage={vi.fn()}
      />,
    );
    expect(screen.getByRole("button", { name: /^Worked for .* · 1 step$/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /^Worked for/ }));
    expect(screen.getByText("read")).toBeTruthy();
  });
});

describe("ChatPane — an interrupted turn is marked, not pending", () => {
  it("shows a discreet interrupted note and no assistant bubble", () => {
    const profile = { name: "a", model: "x/y" };
    const turn = { at: 0, user: "do a long research", assistant: "", tools: [], unfinished: true };
    render(
      <ChatPane
        view={{ kind: "profile", profile: profile.name, sessionId: "s1" }}
        profiles={[profile]}
        activeProfile={profile}
        sessionData={{ turns: [turn], last_ctx_tokens: 0 }}
        onSend={vi.fn()}
        onRewriteMessage={vi.fn()}
        onRetryMessage={vi.fn()}
      />,
    );
    expect(screen.getByText("Interrupted before final reply")).toBeTruthy();
    expect(screen.queryByLabelText("Copy response")).toBeNull();
  });
});

describe("ChatPane — a still-running turn reads as in progress, not interrupted", () => {
  const profile = { name: "a", model: "x/y" };
  const stub = { at: 0, user: "do a long research", assistant: "", tools: [] };

  it("shows the live working line, with Stop, when the daemon reports the session in_flight", () => {
    render(
      <ChatPane
        view={{ kind: "profile", profile: profile.name, sessionId: "s1" }}
        profiles={[profile]}
        activeProfile={profile}
        sessionData={{ turns: [stub], last_ctx_tokens: 0, in_flight: true }}
        onSend={vi.fn()}
        onRewriteMessage={vi.fn()}
        onRetryMessage={vi.fn()}
      />,
    );
    expect(screen.getByText(/^Working/)).toBeTruthy();
    expect(screen.getByText("do a long research")).toBeTruthy();
    expect(screen.queryByText("Still working…")).toBeNull();
    expect(screen.queryByText("Interrupted before final reply")).toBeNull();
  });

  it("shows nothing for the same stub when the session is not in_flight", () => {
    render(
      <ChatPane
        view={{ kind: "profile", profile: profile.name, sessionId: "s1" }}
        profiles={[profile]}
        activeProfile={profile}
        sessionData={{ turns: [stub], last_ctx_tokens: 0, in_flight: false }}
        onSend={vi.fn()}
        onRewriteMessage={vi.fn()}
        onRetryMessage={vi.fn()}
      />,
    );
    expect(screen.queryByText(/^Working/)).toBeNull();
    expect(screen.queryByText("Interrupted before final reply")).toBeNull();
  });

  it("a genuinely interrupted turn still wins over in_flight", () => {
    const interrupted = { ...stub, unfinished: true };
    render(
      <ChatPane
        view={{ kind: "profile", profile: profile.name, sessionId: "s1" }}
        profiles={[profile]}
        activeProfile={profile}
        sessionData={{ turns: [interrupted], last_ctx_tokens: 0, in_flight: true }}
        onSend={vi.fn()}
        onRewriteMessage={vi.fn()}
        onRetryMessage={vi.fn()}
      />,
    );
    expect(screen.getByText("Interrupted before final reply")).toBeTruthy();
    expect(screen.queryByText(/^Working/)).toBeNull();
  });
});
