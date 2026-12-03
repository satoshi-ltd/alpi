import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, fireEvent, screen, cleanup, waitFor } from "@testing-library/react";
import { invoke } from "@tauri-apps/api/core";

import ApprovalModal from "./ApprovalModal.jsx";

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

  it("flags the alert with the danger icon, not a profile glyph", () => {
    render(<ApprovalModal requests={[REQUEST]} onResolved={() => {}} />);
    const dialog = screen.getByRole("dialog");
    expect(dialog.querySelector('[data-icon="triangle-alert"]')).toBeTruthy();
    expect(dialog.querySelector(".ds-diamond")).toBeNull();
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

  it("keeps the auto-deny countdown on its own line so a long name never cuts it", () => {
    render(<ApprovalModal requests={[{ ...REQUEST, deadline: Date.now() + 30_000 }]} onResolved={() => {}} />);
    const deadline = screen.getByText(/^auto-deny in \d+s$/);
    expect(deadline.className).toContain("deadline");
    expect(deadline.closest("[class*='who']")).toBeNull();
  });

  it("denies on Escape and names the dialog", async () => {
    const onResolved = vi.fn();
    render(<ApprovalModal requests={[REQUEST]} onResolved={onResolved} />);
    expect(screen.getByRole("dialog", { name: "Allow this command?" })).toBeInTheDocument();
    fireEvent.keyDown(document.body, { key: "Escape" });
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("approval_respond", { requestId: "a1", choice: "deny" }));
    expect(onResolved).toHaveBeenCalledWith("a1", "deny");
  });

  it("keeps Deny in the footer and disables the choices while a reply is in flight", async () => {
    let settle;
    invoke.mockImplementation(() => new Promise((resolve) => { settle = resolve; }));
    render(<ApprovalModal requests={[REQUEST]} onResolved={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: /Allow once/ }));
    expect(screen.getByRole("button", { name: "Deny" })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Always allow/ })).toBeDisabled();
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