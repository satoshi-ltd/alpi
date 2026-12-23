import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, render, fireEvent, screen, cleanup, waitFor } from "@testing-library/react";
import { invoke } from "@tauri-apps/api/core";

import ApprovalModal from "./ApprovalModal.jsx";

const guard = vi.hoisted(() => ({ on: false }));
vi.mock("../../../common/approval.mjs", async (load) => {
  const real = await load();
  return { ...real, justShown: (...args) => guard.on && real.justShown(...args) };
});

const REQUEST = {
  request_id: "a1",
  profile: "doc",
  command: "rm -rf build",
  cwd: "/tmp/x",
  severity: "caution",
  deadline: Date.now() + 60_000,
};

describe("ApprovalModal", () => {
  beforeEach(() => {
    invoke.mockReset();
    invoke.mockResolvedValue({ ok: true });
  });

  afterEach(() => {
    cleanup();
  });

  it("asks in one form: who, the command, its folder, the kind, then Deny and Allow once, with nothing red", () => {
    render(<ApprovalModal requests={[{ ...REQUEST, pattern: "recursive rm", grants: ["session", "always"] }]} onResolved={() => {}} />);
    const dialog = screen.getByRole("dialog");
    expect(dialog.querySelector('[data-icon="triangle-alert"]')).toBeNull();
    const order = ["wants to run a command", "rm -rf build", "/tmp/x", "alpi asks before any recursive rm.", "Deny", "Allow once", "Stop asking for any recursive rm in doc", "Until alpi restarts", "From now on"];
    const at = order.map((text) => dialog.textContent.indexOf(text));
    expect(at).not.toContain(-1);
    expect([...at].sort((x, y) => x - y)).toEqual(at);
    expect(screen.getByRole("button", { name: "Deny" }).dataset.variant).toBe("secondary");
    expect(screen.getByRole("button", { name: "Allow once" }).dataset.variant).toBe("primary");
    expect(dialog.querySelectorAll('[data-variant="danger"]')).toHaveLength(0);
  });

  it("answers the standing choices with the words the daemon takes", async () => {
    render(<ApprovalModal requests={[{ ...REQUEST, pattern: "recursive rm", grants: ["session", "always"] }]} onResolved={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: /Until alpi restarts/ }));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("approval_respond", { requestId: "a1", choice: "session" }));
  });

  it("offers no standing answer for a command the daemon could not read", () => {
    render(<ApprovalModal requests={[{ ...REQUEST, pattern: "command could not be checked", grants: [] }]} onResolved={() => {}} />);
    expect(screen.queryByRole("group")).toBeNull();
    expect(screen.getByText(/could not check this command/)).toBeInTheDocument();
  });

  it("offers an older daemon only the saved answer, because its session answer covered every profile", () => {
    render(<ApprovalModal requests={[{ ...REQUEST, pattern: "recursive rm", grants: null }]} onResolved={() => {}} />);
    expect(screen.queryByRole("button", { name: /Until alpi restarts/ })).toBeNull();
    expect(screen.getByRole("button", { name: /From now on/ }).textContent).toContain("it is saved in config.yaml");
  });

  it("tells a member that an admin takes it back", () => {
    render(<ApprovalModal requests={[{ ...REQUEST, pattern: "recursive rm", grants: ["always"] }]} onResolved={() => {}} manages={false} />);
    expect(screen.getByRole("button", { name: /From now on/ }).textContent).toContain("an admin can take it back in doc’s settings");
  });

  describe("a scheduled job's request", () => {
    const PARKED = { ...REQUEST, request_id: "p1", pattern: "recursive rm", grants: ["always"], parked: true, job_title: "Weekly invoices", askedAt: Date.now() - 3_600_000, deadline: Date.now() + 82_800_000 };
    const open = (props = {}) => {
      const onLater = vi.fn();
      const onResolved = vi.fn();
      render(<ApprovalModal requests={[{ ...PARKED, ...props }]} onResolved={onResolved} onLater={onLater} />);
      return { onLater, onResolved };
    };

    it("names the job and the time it waits until, never in seconds", () => {
      open();
      const text = screen.getByRole("dialog").textContent;
      expect(text).toContain("paused in Weekly invoices");
      expect(text).toMatch(/since \d\d:\d\d/);
      expect(text).toMatch(/It waits until (tomorrow )?\d\d:\d\d\. Your answer starts one more run of Weekly invoices\./);
      expect(text).not.toMatch(/denied in/);
      expect(screen.getByRole("button", { name: "Allow and run" })).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /Until alpi restarts/ })).toBeNull();
    });

    it.each([
      ["Decide later", () => fireEvent.click(screen.getByRole("button", { name: "Decide later" }))],
      ["Escape", () => fireEvent.keyDown(document.body, { key: "Escape" })],
      ["the backdrop", () => fireEvent.mouseDown(screen.getByRole("dialog").parentElement)],
    ])("leaves it waiting on %s and sends no answer", async (_name, leave) => {
      const { onLater, onResolved } = open();
      leave();
      await waitFor(() => expect(onLater).toHaveBeenCalledWith("p1"));
      expect(invoke).not.toHaveBeenCalled();
      expect(onResolved).not.toHaveBeenCalled();
    });

    it("still denies when Deny is pressed", async () => {
      open();
      fireEvent.click(screen.getByRole("button", { name: "Deny" }));
      await waitFor(() => expect(invoke).toHaveBeenCalledWith("approval_respond", { requestId: "p1", choice: "deny" }));
    });
  });

  describe("when a request appears under a press aimed at something else", () => {
    beforeEach(() => {
      guard.on = true;
      vi.useFakeTimers({ toFake: ["Date"], now: Date.now() });
    });
    afterEach(() => {
      guard.on = false;
      vi.useRealTimers();
    });
    const allow = () => fireEvent.click([...document.querySelectorAll('[role="dialog"]')].at(-1).querySelector('button[data-variant="primary"]'));

    it.each([
      ["in place of another", (view) => view.rerender(<ApprovalModal requests={[{ ...REQUEST, request_id: "a2" }]} onResolved={() => {}} />)],
      ["a moment after another left", (view) => {
        view.rerender(<ApprovalModal requests={[]} onResolved={() => {}} />);
        view.rerender(<ApprovalModal requests={[{ ...REQUEST, request_id: "a2" }]} onResolved={() => {}} />);
      }],
    ])("takes no answer at first %s, then takes it", async (_name, swap) => {
      const view = render(<ApprovalModal requests={[REQUEST]} onResolved={() => {}} />);
      vi.setSystemTime(Date.now() + 5_000);
      swap(view);
      allow();
      fireEvent.keyDown(document.body, { key: "Escape" });
      expect(invoke).not.toHaveBeenCalled();
      vi.setSystemTime(Date.now() + 700);
      allow();
      await waitFor(() => expect(invoke).toHaveBeenCalledWith("approval_respond", { requestId: "a2", choice: "once" }));
    });
  });

  it("keeps the failure of an answer with its own request, not with the one that took its place", async () => {
    let fail;
    invoke.mockImplementationOnce(() => new Promise((_, reject) => { fail = reject; }));
    const paused = { ...REQUEST, request_id: "p1", parked: true };
    const view = render(<ApprovalModal requests={[paused]} onResolved={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Allow and run" }));
    view.rerender(<ApprovalModal requests={[REQUEST, paused]} onResolved={() => {}} />);
    expect(screen.getByRole("button", { name: "Allow once" }).disabled).toBe(false);
    await act(async () => { fail(new Error("socket closed")); });
    expect(screen.queryByText("socket closed")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Allow once" }));
    await waitFor(() => expect(invoke).toHaveBeenCalledTimes(2));
    view.rerender(<ApprovalModal requests={[paused]} onResolved={() => {}} />);
    expect(screen.getByText("socket closed")).toBeInTheDocument();
  });

  it("keeps a live request open when the backdrop is pressed", () => {
    render(<ApprovalModal requests={[REQUEST]} onResolved={() => {}} />);
    fireEvent.mouseDown(screen.getByRole("dialog").parentElement);
    expect(invoke).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("says who asks before it says danger: the asking profile's object and name, no red ALERT", () => {
    const { container } = render(
      <ApprovalModal requests={[REQUEST]} onResolved={() => {}} profiles={[{ name: REQUEST.profile, shape: "heart", accent: "#f36a8a" }]} />,
    );
    const dialog = screen.getByRole("dialog");
    expect(dialog.querySelector("[data-shape]").dataset.shape).toBe("heart");
    expect(screen.queryByText("ALERT")).toBeNull();
    expect(container.ownerDocument.body.textContent).toContain("wants to run a command");
  });

  it("never lets a long name cut the countdown", () => {
    render(<ApprovalModal requests={[{ ...REQUEST, deadline: Date.now() + 30_000 }]} onResolved={() => {}} />);
    const deadline = screen.getByText(/^denied in \d+ s$/);
    expect(deadline.className).toContain("timing");
  });

  it("denies on Escape and names the dialog", async () => {
    const onResolved = vi.fn();
    render(<ApprovalModal requests={[REQUEST]} onResolved={onResolved} />);
    expect(screen.getByRole("dialog", { name: "Allow this command?" })).toBeInTheDocument();
    fireEvent.keyDown(document.body, { key: "Escape" });
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("approval_respond", { requestId: "a1", choice: "deny" }));
    expect(onResolved).toHaveBeenCalledWith("a1", "deny");
  });

  it("disables every answer while a reply is in flight", async () => {
    let settle;
    invoke.mockImplementation(() => new Promise((resolve) => { settle = resolve; }));
    render(<ApprovalModal requests={[{ ...REQUEST, pattern: "recursive rm", grants: ["always"] }]} onResolved={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: /Allow once/ }));
    expect(screen.getByRole("button", { name: "Deny" })).toBeDisabled();
    expect(screen.getByRole("button", { name: /From now on/ })).toBeDisabled();
    settle({ ok: true });
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("approval_respond", { requestId: "a1", choice: "once" }));
  });

  describe("the asker's mark wears its live state", () => {
    const profiles = [{ name: REQUEST.profile, shape: "heart", accent: "#f36a8a" }];
    const mark = () => screen.getByRole("dialog", { hidden: true }).querySelector("[data-shape]");

    it("waits in needs, as the sidebar shows it", () => {
      render(<ApprovalModal requests={[REQUEST]} onResolved={() => {}} profiles={profiles} />);
      expect(mark().dataset.state).toBe("needs");
    });

    it("turns done after an allow and keeps it while the dialog leaves", async () => {
      const view = render(<ApprovalModal requests={[REQUEST]} onResolved={() => {}} profiles={profiles} />);
      fireEvent.click(screen.getByText("Allow once"));
      expect(mark().dataset.state).toBe("done");
      await waitFor(() => expect(invoke).toHaveBeenCalled());
      view.rerender(<ApprovalModal requests={[]} onResolved={() => {}} profiles={profiles} />);
      const leaving = document.querySelector("[data-closing] [data-shape]");
      expect(leaving.dataset.state).toBe("done");
    });

    it("rests idle after Deny", () => {
      render(<ApprovalModal requests={[REQUEST]} onResolved={() => {}} profiles={profiles} />);
      fireEvent.click(screen.getByRole("button", { name: "Deny" }));
      expect(mark().dataset.state).toBe("idle");
    });

    it("goes back to needs when the reply fails, since the request still waits", async () => {
      invoke.mockRejectedValueOnce(new Error("socket closed"));
      render(<ApprovalModal requests={[REQUEST]} onResolved={() => {}} profiles={profiles} />);
      fireEvent.click(screen.getByText("Allow once"));
      await screen.findByText("socket closed");
      expect(mark().dataset.state).toBe("needs");
    });

    it("starts the next request in needs", async () => {
      const view = render(<ApprovalModal requests={[REQUEST]} onResolved={() => {}} profiles={profiles} />);
      fireEvent.click(screen.getByText("Allow once"));
      await waitFor(() => expect(invoke).toHaveBeenCalled());
      view.rerender(<ApprovalModal requests={[{ ...REQUEST, request_id: "a2" }]} onResolved={() => {}} profiles={profiles} />);
      expect(mark().dataset.state).toBe("needs");
    });

    it("reopens an answered request that comes back fully usable, in needs", async () => {
      const view = render(<ApprovalModal requests={[REQUEST]} onResolved={() => {}} profiles={profiles} />);
      fireEvent.click(screen.getByText("Allow once"));
      await waitFor(() => expect(invoke).toHaveBeenCalled());
      view.rerender(<ApprovalModal requests={[]} onResolved={() => {}} profiles={profiles} />);
      view.rerender(<ApprovalModal requests={[{ ...REQUEST }]} onResolved={() => {}} profiles={profiles} />);
      await waitFor(() => expect(screen.getByRole("dialog", { name: "Allow this command?" }).querySelector(":scope [data-shape]")).toBeTruthy());
      const open = [...document.querySelectorAll('[role="dialog"]')].find((d) => !d.closest("[data-closing]"));
      const allow = [...open.querySelectorAll("button")].find((b) => b.textContent.includes("Allow once"));
      expect(allow.disabled).toBe(false);
      expect(open.querySelector("[data-shape]").dataset.state).toBe("needs");
    });

    it("never lends the answered request's done to the next one in the queue", async () => {
      let settle;
      invoke.mockImplementationOnce(() => new Promise((r) => { settle = r; }));
      const view = render(<ApprovalModal requests={[REQUEST]} onResolved={() => {}} profiles={profiles} />);
      fireEvent.click(screen.getByText("Allow once"));
      view.rerender(<ApprovalModal requests={[{ ...REQUEST, request_id: "a2" }]} onResolved={() => {}} profiles={profiles} />);
      expect(mark().dataset.state).toBe("needs");
      settle({ ok: true });
    });
  });
});
