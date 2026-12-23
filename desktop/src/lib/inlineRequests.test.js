import { describe, expect, it } from "vitest";

import { openRequests } from "../../../common/approval.mjs";
import { belongsToChat, modalRequests, splitInline } from "./inlineRequests.js";

describe("belongsToChat", () => {
  const scope = { profile: "doc", sessionIds: ["s1", null], live: false };

  it("matches the open chat's profile and session", () => {
    expect(belongsToChat({ profile: "doc", session_id: "s1" }, scope)).toBe(true);
    expect(belongsToChat({ profile: "doc", session_id: "s2" }, scope)).toBe(false);
    expect(belongsToChat({ profile: "other", session_id: "s1" }, scope)).toBe(false);
  });

  it("inlines a session-less request only while the open chat has a live turn", () => {
    expect(belongsToChat({ profile: "doc", session_id: null }, scope)).toBe(false);
    expect(belongsToChat({ profile: "doc" }, { profile: "doc", sessionIds: ["s1"], live: true })).toBe(true);
    expect(belongsToChat({ profile: "doc" }, { profile: "doc", sessionIds: [null], live: false })).toBe(false);
  });

  it("never puts a scheduled job's request in the open chat", () => {
    expect(belongsToChat({ profile: "doc", session_id: null, parked: true }, { profile: "doc", sessionIds: ["s1"], live: true })).toBe(false);
  });

  it("never claims a request when no chat is open", () => {
    expect(belongsToChat({ profile: "doc", session_id: "s1" }, { profile: null, sessionIds: ["s1"] })).toBe(false);
  });
});

describe("splitInline", () => {
  it("keeps queue order in both halves", () => {
    const q = [
      { request_id: "a", profile: "doc", session_id: "s1" },
      { request_id: "b", profile: "other", session_id: "x" },
      { request_id: "c", profile: "doc", session_id: "s1" },
    ];
    const { inline, modal } = splitInline(q, { profile: "doc", sessionIds: ["s1"] });
    expect(inline.map((r) => r.request_id)).toEqual(["a", "c"]);
    expect(modal.map((r) => r.request_id)).toEqual(["b"]);
  });
});

describe("modalRequests", () => {
  const scope = { profile: "doc", sessionIds: ["s1"], live: true };
  const paused = { request_id: "p", profile: "doc", session_id: null, parked: true };
  const here = { request_id: "here", profile: "doc", session_id: "s1" };
  const away = { request_id: "away", profile: "other", session_id: "x" };
  const split = (queue) => splitInline(openRequests(queue, "p"), scope);
  const ids = ({ approvals, clarifications }) => [approvals.map((r) => r.request_id), clarifications.map((r) => r.request_id)];

  it("opens the one under review when nothing live asks", () => {
    expect(ids(modalRequests(split([paused]), split([])))).toEqual([["p"], []]);
    expect(ids(modalRequests(split([]), split([paused])))).toEqual([[], ["p"]]);
  });

  it.each([
    ["a command in the chat below", [paused, here], [], [[], []]],
    ["a question in the chat below", [paused], [here], [[], []]],
    ["a question somewhere else", [paused], [away], [[], ["away"]]],
    ["a command somewhere else", [away], [paused], [["away"], []]],
  ])("takes it off the screen while a live request asks: %s", (_name, approvals, clarifications, shown) => {
    expect(ids(modalRequests(split(approvals), split(clarifications)))).toEqual(shown);
  });
});
