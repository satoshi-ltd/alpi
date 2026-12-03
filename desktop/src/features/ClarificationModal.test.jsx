import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, fireEvent, screen, cleanup, waitFor } from "@testing-library/react";
import { invoke } from "@tauri-apps/api/core";

import ClarificationModal from "./ClarificationModal.jsx";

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
