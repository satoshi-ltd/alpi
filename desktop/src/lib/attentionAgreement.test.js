import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { failingJobs, groupActivity } from "../../../common/activityGroups.mjs";
import { jobGroups } from "../../../common/attention.mjs";
import { trayModel } from "../tray/trayModel.js";
import { rosterStates } from "../hooks/useActivity.js";
import { buildTraySnapshot } from "./traySnapshot.js";

const SNAP = JSON.parse(readFileSync(join(process.cwd(), "../tests/fixtures/attention_snapshot.json"), "utf8"));
const nowMs = SNAP.now * 1000;

describe("one snapshot, every desktop surface", () => {
  const groups = groupActivity(SNAP.activity, { nowMs });
  const tray = buildTraySnapshot({ connection: { id: "local", kind: "local", status: "online" }, activity: SNAP.activity, nowMs });

  it("agrees on Needs you", () => {
    expect(groups.counts.needs).toBe(SNAP.needs_you);
    expect(tray.needs.total).toBe(SNAP.needs_you);
    expect(trayModel(tray, nowMs).title).toBe("2 need you");
  });

  it("agrees on To fix", () => {
    expect(failingJobs(groups).map((j) => j.job_id)).toEqual(SNAP.to_fix);
    expect(trayModel(tray, nowMs).failing.title).toBe("3 jobs failed");
    expect(rosterStates(SNAP.activity).profiles).toEqual({ abby: "needs-you", doc: "needs-you", clonara: "failed" });
    const running = new Set(SNAP.activity.running.map((run) => run.job_id));
    const panel = jobGroups(SNAP.activity.scheduled.map((job) => ({ ...job, id: job.job_id })), (id) => running.has(id)).find((g) => g.id === "fix");
    expect([panel.label, panel.jobs.map((j) => j.job_id).sort()]).toEqual(["To fix", [...SNAP.to_fix].sort()]);
  });
});
