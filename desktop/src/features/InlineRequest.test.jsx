import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { invoke } from "@tauri-apps/api/core";

import { InlineApproval, InlineClarification } from "./InlineRequest.jsx";

const guard = vi.hoisted(() => ({ on: false }));
vi.mock("../../../common/approval.mjs", async (load) => {
  const real = await load();
  return { ...real, justShown: (...args) => guard.on && real.justShown(...args) };
});

beforeEach(() => {
  invoke.mockReset();
  invoke.mockImplementation(async () => ({ ok: true }));
});

const approval = { request_id: "r1", profile: "doc", command: "rm -rf dist", severity: "caution", deadline: Date.now() + 42_000 };

describe("InlineApproval", () => {
  it("takes no answer in its first moments, when a double click was aimed at the card before it", async () => {
    guard.on = true;
    vi.useFakeTimers({ toFake: ["Date"], now: Date.now() });
    try {
      const { unmount } = render(<InlineApproval request={approval} onResolved={() => {}} />);
      unmount();
      render(<InlineApproval request={{ ...approval, request_id: "r2" }} onResolved={() => {}} />);
      fireEvent.click(screen.getByRole("button", { name: "Allow once" }));
      expect(invoke).not.toHaveBeenCalled();
      vi.setSystemTime(Date.now() + 700);
      fireEvent.click(screen.getByRole("button", { name: "Allow once" }));
      await waitFor(() => expect(invoke).toHaveBeenCalledWith("approval_respond", { requestId: "r2", choice: "once" }));
    } finally {
      vi.useRealTimers();
      guard.on = false;
    }
  });

  it("asks with the same parts as the dialog and folds the standing answers into a menu", async () => {
    const onResolved = vi.fn();
    render(<InlineApproval request={{ ...approval, cwd: "/work", pattern: "recursive rm", grants: ["session", "always"] }} onResolved={onResolved} />);
    expect(screen.getByText("rm -rf dist")).toBeTruthy();
    expect(screen.getByText("alpi asks before any recursive rm.")).toBeTruthy();
    expect(screen.getByText(/denied in 4\d s/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Deny" }).dataset.variant).toBe("secondary");
    expect(screen.queryByText("Until alpi restarts")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Stop asking for any recursive rm" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: /Until alpi restarts/ }));
    await waitFor(() => expect(onResolved).toHaveBeenCalledWith("r1", "session"));
    expect(invoke).toHaveBeenCalledWith("approval_respond", { requestId: "r1", choice: "session" });
  });

  it("closes the menu on Escape without answering", async () => {
    render(<InlineApproval request={{ ...approval, pattern: "recursive rm", grants: ["session", "always"] }} onResolved={() => {}} />);
    const trigger = screen.getByRole("button", { name: "Stop asking for any recursive rm" });
    fireEvent.click(trigger);
    const row = await screen.findByRole("menuitem", { name: /From now on/ });
    fireEvent.keyDown(row, { key: "Escape" });
    await waitFor(() => expect(trigger).toHaveAttribute("aria-expanded", "false"));
    expect(invoke).not.toHaveBeenCalled();
    fireEvent.click(trigger);
    fireEvent.keyDown(trigger, { key: "Escape" });
    await waitFor(() => expect(trigger).toHaveAttribute("aria-expanded", "false"));
    expect(invoke).not.toHaveBeenCalled();
  });

  it("has no menu when the daemon could not read the command", () => {
    render(<InlineApproval request={{ ...approval, pattern: "command could not be checked", grants: [] }} onResolved={() => {}} />);
    expect(screen.queryByRole("button", { name: /Stop asking/ })).toBeNull();
  });

  it("denies on Escape while focus is inside it", async () => {
    const onResolved = vi.fn();
    render(<InlineApproval request={approval} onResolved={onResolved} />);
    const once = screen.getByRole("button", { name: "Allow once" });
    once.focus();
    fireEvent.keyDown(once, { key: "Escape" });
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("approval_respond", { requestId: "r1", choice: "deny" }));
  });
});

describe("InlineClarification", () => {
  it("answers a single-choice question with the picked label", async () => {
    const onResolved = vi.fn();
    render(
      <InlineClarification
        request={{ request_id: "q1", profile: "doc", question: "Which env?", choices: [{ label: "prod" }, { label: "staging" }, { label: "dev" }], allow_other: false, multi: false }}
        onResolved={onResolved}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "staging" }));
    await waitFor(() => expect(onResolved).toHaveBeenCalledWith("q1", "staging"));
    expect(invoke).toHaveBeenCalledWith("clarification_respond", { requestId: "q1", choice: "staging" });
  });

  it("cancels on Escape", async () => {
    render(
      <InlineClarification
        request={{ request_id: "q2", profile: "doc", question: "Go?", choices: [{ label: "Yes" }, { label: "No" }], allow_other: false, multi: false }}
      />,
    );
    const yes = screen.getByRole("button", { name: "Yes" });
    fireEvent.keyDown(yes, { key: "Escape" });
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("clarification_respond", { requestId: "q2", choice: "User cancelled clarification." }));
  });
});
