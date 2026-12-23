import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, fireEvent, screen, cleanup, waitFor } from "@testing-library/react";
import { invoke } from "@tauri-apps/api/core";

import ClarificationModal from "./ClarificationModal.jsx";

const guard = vi.hoisted(() => ({ on: false }));
vi.mock("../../../common/approval.mjs", async (load) => {
  const real = await load();
  return { ...real, justShown: (...args) => guard.on && real.justShown(...args) };
});

const SAMPLE_SINGLE = {
  request_id: "r1",
  question: "Pick one?",
  choices: [
    { label: "Python", description: "" },
    { label: "Rust", description: "" },
    { label: "Go", description: "" },
  ],
  allow_other: true,
  multi: false,
  deadline: Date.now() + 60_000,
};

const SAMPLE_MULTI = {
  request_id: "r-multi",
  question: "Pick many?",
  choices: [
    { label: "Sleep summary", description: "" },
    { label: "Training load", description: "" },
    { label: "Recovery breakdown", description: "" },
  ],
  allow_other: false,
  multi: true,
  deadline: Date.now() + 60_000,
};

describe("ClarificationModal", () => {
  beforeEach(() => {
    invoke.mockReset();
  });

  afterEach(() => {
    cleanup();
  });

  it("calls onResolved and clears state on a successful answer", async () => {
    invoke.mockImplementation(async (cmd) => {
      if (cmd === "clarification_respond") return { ok: true };
      return null;
    });
    const onResolved = vi.fn();
    render(<ClarificationModal requests={[SAMPLE_SINGLE]} onResolved={onResolved} />);

    fireEvent.click(screen.getByText("Rust"));

    await waitFor(() => {
      expect(invoke).toHaveBeenCalledWith("clarification_respond", {
        requestId: "r1",
        choice: "Rust",
      });
    });
    expect(onResolved).toHaveBeenCalledWith("r1", "Rust");
  });

  it("keeps the modal open and surfaces the reason when the server rejects", async () => {
    invoke.mockImplementation(async (cmd) => {
      if (cmd === "clarification_respond") {
        return { ok: false, reason: "choice does not match any offered label" };
      }
      return null;
    });
    const onResolved = vi.fn();
    render(<ClarificationModal requests={[SAMPLE_SINGLE]} onResolved={onResolved} />);

    fireEvent.click(screen.getByText("Python"));

    await screen.findByText(/choice does not match any offered label/);
    expect(onResolved).not.toHaveBeenCalled();
    // Question is still on screen — the user can retry.
    expect(screen.getByText("Pick one?")).toBeInTheDocument();
  });

  it("multi mode wires JSON-array string of picked labels", async () => {
    invoke.mockImplementation(async (cmd) => {
      if (cmd === "clarification_respond") return { ok: true };
      return null;
    });
    render(<ClarificationModal requests={[SAMPLE_MULTI]} onResolved={() => {}} />);

    fireEvent.click(screen.getByText("Training load"));
    fireEvent.click(screen.getByText("Recovery breakdown"));
    fireEvent.click(screen.getByText(/Continue · 2/));

    await waitFor(() => {
      expect(invoke).toHaveBeenCalledWith("clarification_respond", {
        requestId: "r-multi",
        choice: JSON.stringify(["Training load", "Recovery breakdown"]),
      });
    });
  });

  it("cancels the question on Escape and names the dialog after it", async () => {
    invoke.mockResolvedValue({ ok: true });
    render(<ClarificationModal requests={[SAMPLE_SINGLE]} onResolved={() => {}} />);
    expect(screen.getByRole("dialog", { name: "Pick one?" })).toBeInTheDocument();
    fireEvent.keyDown(document.body, { key: "Escape" });
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("clarification_respond", {
      requestId: "r1",
      choice: "User cancelled clarification.",
    }));
  });

  it("leaves free-text mode on Escape without cancelling the question", async () => {
    invoke.mockResolvedValue({ ok: true });
    render(<ClarificationModal requests={[SAMPLE_SINGLE]} onResolved={() => {}} />);
    fireEvent.click(screen.getByText("Type your own…"));
    const box = screen.getByPlaceholderText("Type your answer…");
    fireEvent.keyDown(box, { key: "Escape" });
    expect(screen.queryByPlaceholderText("Type your answer…")).not.toBeInTheDocument();
    expect(screen.getByText("Type your own…")).toBeInTheDocument();
    expect(invoke).not.toHaveBeenCalled();
  });

  it("does not submit a half-typed answer when Enter commits an input-method composition", async () => {
    invoke.mockResolvedValue({ ok: true });
    render(<ClarificationModal requests={[SAMPLE_SINGLE]} onResolved={() => {}} />);
    fireEvent.click(screen.getByText("Type your own…"));
    const box = screen.getByPlaceholderText("Type your answer…");
    fireEvent.change(box, { target: { value: "に" } });
    fireEvent.keyDown(box, { key: "Enter", keyCode: 229, isComposing: true });
    expect(invoke).not.toHaveBeenCalled();
    expect(screen.getByPlaceholderText("Type your answer…")).toBeInTheDocument();
    fireEvent.keyDown(box, { key: "Escape", isComposing: true });
    expect(screen.getByPlaceholderText("Type your answer…")).toBeInTheDocument();
  });

  describe("a scheduled job's question", () => {
    const PARKED = { request_id: "p1", profile: "doc", question: "Publish it?", choices: [{ label: "Yes" }, { label: "No" }, { label: "Wait" }], allow_other: false, multi: false, parked: true, job_title: "Release notes", askedAt: Date.now() - 60_000, deadline: Date.now() + 80_000_000 };

    it("names the job and the time it waits until, never in seconds", () => {
      render(<ClarificationModal requests={[PARKED]} />);
      const text = screen.getByRole("dialog").textContent;
      expect(text).toContain("paused in Release notes");
      expect(text).toMatch(/It waits until (tomorrow )?\d\d:\d\d\. Your answer starts one more run of Release notes\./);
      expect(text).not.toMatch(/auto-cancel/);
    });

    it.each([
      ["Decide later", () => fireEvent.click(screen.getByRole("button", { name: "Decide later" }))],
      ["Close", () => fireEvent.click(screen.getByRole("button", { name: "Close" }))],
      ["Escape", () => fireEvent.keyDown(document.body, { key: "Escape" })],
      ["the backdrop", () => fireEvent.mouseDown(screen.getByRole("dialog").parentElement)],
    ])("leaves it waiting on %s and sends no answer", async (_name, leave) => {
      const onLater = vi.fn();
      render(<ClarificationModal requests={[PARKED]} onLater={onLater} />);
      leave();
      await waitFor(() => expect(onLater).toHaveBeenCalledWith("p1"));
      expect(invoke).not.toHaveBeenCalled();
    });

    it("clears it only when Skip is pressed", async () => {
      render(<ClarificationModal requests={[PARKED]} onResolved={() => {}} />);
      fireEvent.click(screen.getByRole("button", { name: "Skip" }));
      await waitFor(() => expect(invoke).toHaveBeenCalledWith("clarification_respond", { requestId: "p1", choice: "User cancelled clarification." }));
    });
  });

  it("takes no answer in its first moments, when the press was aimed at what was there before", () => {
    guard.on = true;
    try {
      const view = render(<ClarificationModal requests={[{ ...SAMPLE_SINGLE, request_id: "p1", parked: true }]} onResolved={() => {}} />);
      view.rerender(<ClarificationModal requests={[SAMPLE_SINGLE]} onResolved={() => {}} />);
      fireEvent.keyDown(document.body, { key: "Escape" });
      fireEvent.click(screen.getByRole("button", { name: "Rust" }));
      expect(invoke).not.toHaveBeenCalled();
    } finally {
      guard.on = false;
    }
  });

  it("keeps what was typed for a paused question while a live one takes its place", () => {
    const paused = { ...SAMPLE_SINGLE, request_id: "p1", parked: true };
    const view = render(<ClarificationModal requests={[paused]} onResolved={() => {}} />);
    fireEvent.click(screen.getByText("Type your own…"));
    fireEvent.change(screen.getByPlaceholderText("Type your answer…"), { target: { value: "Zig, half" } });
    view.rerender(<ClarificationModal requests={[SAMPLE_SINGLE, paused]} onResolved={() => {}} />);
    expect(screen.queryByPlaceholderText("Type your answer…")).toBeNull();
    view.rerender(<ClarificationModal requests={[paused]} onResolved={() => {}} />);
    expect(screen.getByPlaceholderText("Type your answer…").value).toBe("Zig, half");
  });

  it("names the asking profile with its mark in needs", () => {
    render(
      <ClarificationModal
        requests={[{ ...SAMPLE_SINGLE, profile: "doc" }]}
        onResolved={() => {}}
        profiles={[{ name: "doc", shape: "heart", accent: "#f36a8a" }]}
      />,
    );
    const mark = screen.getByRole("dialog").querySelector("[data-shape]");
    expect(mark.dataset.shape).toBe("heart");
    expect(mark.dataset.state).toBe("needs");
    expect(screen.getByText("doc")).toBeInTheDocument();
  });

  it("shows no mark for a request without a profile", () => {
    render(<ClarificationModal requests={[SAMPLE_SINGLE]} onResolved={() => {}} />);
    expect(screen.getByRole("dialog").querySelector("[data-shape]")).toBeNull();
  });
});
