import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import ChatPane from "./ChatPane.jsx";

globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
globalThis.Element.prototype.scrollTo ??= () => {};

function renderWithTurn(turn, profiles) {
  const profile = { name: "lens", model: "x/y" };
  return render(
    <ChatPane
      view={{ kind: "profile", profile: profile.name, sessionId: "s1" }}
      profiles={profiles ?? [profile]}
      activeProfile={profile}
      sessionData={{ turns: [turn], last_ctx_tokens: 0 }}
      onSend={vi.fn()}
      onRewriteMessage={vi.fn()}
      onRetryMessage={vi.fn()}
    />,
  );
}

const PEER_TURN = {
  at: 0,
  user: "@lingua traduce esto",
  assistant: "«Hola, ¿cómo le va?» es la opción canónica.",
  tools: [
    {
      name: "peer",
      args: { peer_id: "lingua", prompt: "traduce esto" },
      tool_id: "p1",
      ok: true,
      at: 1,
      duration_s: 1,
      output: "«Hola, ¿cómo le va?» es la opción canónica.\n\n---\ntokens: in=1 out=2 · cost=$0.0001",
    },
  ],
};

describe("ChatPane — @mention peer reply card", () => {
  it("renders the peer answer as an attributed card, footer stripped", () => {
    renderWithTurn(PEER_TURN);
    expect(screen.getByText("@lingua")).toBeTruthy();
    expect(screen.getByText(/opción canónica/)).toBeTruthy();
    expect(screen.queryByText(/tokens:/)).toBeNull();
  });

  it("keeps the peer tool-call row behind the work line (the card does not replace it)", () => {
    renderWithTurn(PEER_TURN);
    fireEvent.click(screen.getByRole("button", { name: /^Worked/ }));
    expect(screen.getByText("peer")).toBeTruthy();
  });

  it("does not duplicate the reply as a separate assistant bubble", () => {
    renderWithTurn(PEER_TURN);
    expect(screen.getAllByText(/opción canónica/)).toHaveLength(1);
  });

  it("tints the card with the mentioned peer's own accent", () => {
    const { container } = renderWithTurn(PEER_TURN, [
      { name: "lens", model: "x/y", accent: "#111111" },
      { name: "lingua", model: "x/y", accent: "#abcdef" },
    ]);
    const card = container.querySelector('[style*="#abcdef"]');
    expect(card).toBeTruthy();
    expect(card.getAttribute("style")).toContain("#abcdef");
  });

  it("shows the profile's own answer as its own when it only consulted the peer", () => {
    renderWithTurn({
      ...PEER_TURN,
      user: "traduce esto con ayuda de lingua",
      assistant: "Lingua propone «Hola, ¿cómo le va?»; yo usaría algo más cercano.",
    });
    expect(screen.queryByText("@lingua")).toBeNull();
    expect(screen.getByText(/algo más cercano/)).toBeTruthy();
  });

  it("keeps the card for a message sent to the peer whose stored result is a 400-character cut", () => {
    const reply = "palabra ".repeat(120).trim();
    renderWithTurn({
      ...PEER_TURN,
      assistant: reply,
      tools: [{ ...PEER_TURN.tools[0], output: undefined, result: reply.slice(0, 400) }],
    });
    expect(screen.getByText("@lingua")).toBeTruthy();
  });

  it("keeps the card for a relay answer whose live output was cut inside the usage footer", () => {
    const reply = "palabra ".repeat(499).trim();
    const output = `${`${reply}\n\n---\ntokens: in=1 out=2`.slice(0, reply.length + 9)}…`;
    renderWithTurn({
      ...PEER_TURN,
      user: "qué dice el contrato",
      assistant: reply,
      tools: [{ ...PEER_TURN.tools[0], output }],
    });
    expect(screen.getByText("@lingua")).toBeTruthy();
  });

  it("keeps the card for a relay answer stored clipped at the cap", () => {
    const reply = "palabra ".repeat(400).trim();
    renderWithTurn({
      ...PEER_TURN,
      user: "qué dice el contrato",
      assistant: `${reply.slice(0, 2000)}…`,
      tools: [{ ...PEER_TURN.tools[0], output: undefined, result: `${reply.slice(0, 2000)}…` }],
    });
    expect(screen.getByText("@lingua")).toBeTruthy();
  });

  it("does not credit the peer when a bare mention reached the profile instead", () => {
    const { container } = renderWithTurn({ ...PEER_TURN, user: "@lingua", assistant: "Le he preguntado y dice que sí." });
    expect(screen.getAllByText("@lingua")).toHaveLength(1);
    expect(container.querySelector('[class*="peerName"]')).toBeNull();
  });

  it("keeps the card for a relay answer that itself ends in an ellipsis after a rule", () => {
    const reply = "Título\n\n---…";
    renderWithTurn({
      ...PEER_TURN,
      user: "qué dice el contrato",
      assistant: reply,
      tools: [{ ...PEER_TURN.tools[0], output: undefined, result: reply }],
    });
    expect(screen.getAllByText("@lingua")).toHaveLength(1);
  });

  it("does not credit the peer for an answer that merely opens like a short reply", () => {
    renderWithTurn({
      ...PEER_TURN,
      user: "pregunta a lingua si vale",
      assistant: "Sí. Y además conviene revisarlo.",
      tools: [{ ...PEER_TURN.tools[0], output: "Sí." }],
    });
    expect(screen.queryByText("@lingua")).toBeNull();
  });

  it("falls back to a normal assistant bubble with no peer tool", () => {
    renderWithTurn({ at: 0, user: "hola", assistant: "respuesta normal", tools: [] });
    expect(screen.queryByText("replied")).toBeNull();
    expect(screen.getByText("respuesta normal")).toBeTruthy();
  });
});
