import { describe, expect, it } from "vitest";

import { NOT_SHOWN, askReason, justShown, needsTitle, needsWait, openRequests, parkedNote, requestTiming, runsRows, shownRequest, standingAnswers, standingCopy, waitsUntil } from "../../../common/approval.mjs";
import { enqueueRequest } from "./approval-queue.js";
import { enqueueRequest as enqueueQuestion } from "./clarification-queue.js";

const at = (day, hour, minute) => new Date(2026, 11, day, hour, minute).getTime();
const NOW = at(23, 9, 40);

describe("standing answers", () => {
  it("offers what the daemon says it honours, in one order", () => {
    expect(standingAnswers({ pattern: "sudo", grants: ["always", "session"] })).toEqual(["session", "always"]);
    expect(standingAnswers({ pattern: "sudo", grants: ["always"] })).toEqual(["always"]);
    expect(standingAnswers({ pattern: "sudo", grants: [] })).toEqual([]);
    expect(standingAnswers({ pattern: "sudo", grants: ["forever"] })).toEqual([]);
  });

  it("offers an older daemon only the saved answer, and nothing without a readable kind", () => {
    expect(standingAnswers({ pattern: "sudo" })).toEqual(["always"]);
    expect(standingAnswers({ pattern: "command could not be checked" })).toEqual([]);
    expect(standingAnswers({ pattern: "" })).toEqual([]);
  });

  it("says where a saved answer is taken back", () => {
    expect(standingCopy("always", { profile: "abby" }).hint).toBe("you can take it back in abby’s settings");
    expect(standingCopy("always", { profile: "abby", manages: false }).hint).toBe("an admin can take it back in abby’s settings");
    expect(standingCopy("always", { profile: "abby", listed: false }).hint).toBe("it is saved in config.yaml");
  });

  it("says why it asks", () => {
    expect(askReason("recursive rm")).toBe("alpi asks before any recursive rm.");
    expect(askReason("command could not be checked")).toBe("alpi could not check this command, so it asks every time.");
    expect(askReason("")).toBe("");
  });
});

describe("parked requests", () => {
  const parked = { request_id: "p", kind: "approval", parked: true, job_title: "Weekly invoices", title: "rm -rf dist", ts: NOW / 1000, timeout_s: 86_400 };

  it("says a time of day, never a countdown", () => {
    expect(waitsUntil(at(23, 21, 5), NOW)).toBe("21:05");
    expect(waitsUntil(at(24, 9, 40), NOW)).toBe("tomorrow 09:40");
    expect(waitsUntil(at(26, 9, 40), NOW)).toBe("Sat 09:40");
    expect(waitsUntil(null, NOW)).toBe("");
    expect(needsWait(parked, NOW)).toBe("waits until tomorrow 09:40");
    expect(needsWait({ ...parked, parked: false }, NOW)).toBe("");
    expect(parkedNote({ ...parked, deadline: requestTiming(parked).deadline }, NOW)).toBe("It waits until tomorrow 09:40. Your answer starts one more run of Weekly invoices.");
  });

  it("titles a row after the job, and falls back to the command when the daemon names none", () => {
    expect(needsTitle(parked)).toBe("Weekly invoices wants to run a command");
    expect(needsTitle({ ...parked, kind: "clarification" })).toBe("Weekly invoices has a question");
    expect(needsTitle({ ...parked, job_title: null })).toBe("rm -rf dist");
    expect(needsTitle({ kind: "approval", title: "ls" })).toBe("ls");
    expect(needsTitle({ kind: "clarification" })).toBe("has a question");
  });

  it("opens only under review, and behind a live one, which has seconds to be answered", () => {
    const queue = [parked, { request_id: "live" }];
    expect(openRequests(queue, null).map((r) => r.request_id)).toEqual(["live"]);
    expect(openRequests(queue, "p").map((r) => r.request_id)).toEqual(["live", "p"]);
    expect(openRequests([parked], "p").map((r) => r.request_id)).toEqual(["p"]);
  });

  it("takes no answer in the first moments of a request, whatever was there before it", () => {
    const first = shownRequest(NOT_SHOWN, "a", NOW);
    expect(justShown(first, NOW + 100)).toBe(true);
    expect(justShown(first, NOW + 600)).toBe(false);
    expect(shownRequest(first, "a", NOW + 500)).toBe(first);
    expect(justShown(shownRequest(first, "b", NOW + 700), NOW + 800)).toBe(true);
    const afterAGap = shownRequest(shownRequest(first, null, NOW + 700), "b", NOW + 750);
    expect(justShown(afterAGap, NOW + 800)).toBe(true);
    expect(justShown(first, NOW - 3_600_000)).toBe(false);
  });

  it("keeps the job, the wait and the grants through both queues", () => {
    const [command] = enqueueRequest([], { ...parked, command: "rm -rf dist", pattern: "recursive rm", grants: ["always"] });
    expect(command).toMatchObject({ parked: true, job_title: "Weekly invoices", askedAt: NOW, deadline: NOW + 86_400_000, grants: ["always"] });
    const [question] = enqueueQuestion([], { ...parked, question: "Go?", choices: [{ label: "Yes" }, { label: "No" }] });
    expect(question).toMatchObject({ parked: true, job_title: "Weekly invoices", askedAt: NOW });
    expect(enqueueRequest([], { request_id: "x", command: "ls" })[0]).toMatchObject({ parked: false, job_title: "", grants: null });
  });
});

describe("what runs without asking", () => {
  it("keeps the daemon's rows and says what is not a whole kind or not for good", () => {
    expect(runsRows({ entries: [
      { entry: "recursive rm", covers: "kind", until_restart: false },
      { entry: "sudo apt *", covers: "command", until_restart: false },
      { entry: "sudo", covers: "kind", until_restart: true },
      { entry: "" }, null,
    ] })).toEqual([
      { entry: "recursive rm", note: "" },
      { entry: "sudo apt *", note: "commands that match" },
      { entry: "sudo", note: "until alpi restarts" },
    ]);
    expect(runsRows(null)).toEqual([]);
  });
});
