import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import ActivityPanel from "./ActivityPanel.jsx";
import { nameTone } from "../../../common/name.mjs";
import { palettes } from "../../../common/tokens.mjs";
import { ICON_ROLES } from "../../../common/iconRoles.mjs";

const now = Math.floor(Date.now() / 1000);
const future = (s) => new Date(Date.now() + s * 1000).toISOString();

const fail = (profile, id, title, agoS, extra = {}) => ({ profile, job_id: id, title, next_fire: future(3600), last_run_status: "error", last_run_at: now - agoS, ...extra });

const ACTIVITY = {
  needs_you: [{ kind: "approval", request_id: "r1", profile: "builder", title: "run a shell command", ts: now - 12 }],
  running: [
    { kind: "turn", profile: "alpi", session_id: "s1", title: "deploy summary", started_at: now - 42, source: "schedule" },
    { kind: "workgroup", profile: "alpi", workgroup_id: "wg1", hub_id: "alpi", name: "launch-crew", phase: "analyze", phases_done: 1, phases_total: 4 },
  ],
  scheduled: [
    { profile: "doc", job_id: "j1", title: "daily brief", next_fire: future(7200), last_run_status: "ok" },
    { profile: "doc", job_id: "past", title: "overdue", next_fire: future(-600), last_run_status: "ok" },
    fail("sentinel", "a", "Sentinel PR review", 3000, { last_ok_at: new Date((now - 90000) * 1000).toISOString() }),
    fail("sentinel", "b", "Sentinel #force-review watch", 600),
    fail("pulse", "c", "Lobby daily insights", 28800),
    fail("agora", "d", "Agora knowledge refresh", 21600),
  ],
};

function mount(overrides = {}) {
  const props = {
    open: true,
    onClose: vi.fn(),
    activity: ACTIVITY,
    canRetry: true,
    onRetry: vi.fn(async () => {}),
    onReview: vi.fn(),
    onOpenSession: vi.fn(),
    onOpenWorkgroup: vi.fn(),
    onOpenProfile: vi.fn(),
    onOpenJob: vi.fn(),
    ...overrides,
  };
  const view = render(<ActivityPanel {...props} />);
  return { ...props, view };
}

const radio = (name) => screen.getByRole("radio", { name: new RegExp(`^${name}`) });

describe("ActivityPanel dialog", () => {
  it("is a labelled modal dialog with a heading, 520 px wide, so five filters fit on one line at the panel edge", () => {
    mount();
    const dialog = screen.getByRole("dialog", { name: "Activity" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(dialog.style.width).toBe("520px");
    expect(screen.getByRole("heading", { level: 2, name: "Activity" })).toBeInTheDocument();
  });

  it("closes with Escape", () => {
    const props = mount();
    fireEvent.keyDown(document.activeElement || document.body, { key: "Escape" });
    expect(props.onClose).toHaveBeenCalled();
  });

  it("closes from the header button", () => {
    const props = mount();
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(props.onClose).toHaveBeenCalled();
  });
});

describe("ActivityPanel sections", () => {
  it("orders needs you, failing, running, upcoming", () => {
    mount();
    const labels = screen.getAllByRole("region").map((r) => r.getAttribute("aria-label"));
    expect(labels).toEqual(["Needs you", "To fix", "Running", "Upcoming"]);
    expect(screen.getByText("To fix · 4")).toBeInTheDocument();
    expect(screen.getByText("Upcoming · 1")).toBeInTheDocument();
  });

  it("keeps Running and Upcoming apart and lists only future runs", () => {
    mount();
    const upcoming = screen.getByRole("region", { name: "Upcoming" });
    expect(within(upcoming).getByText("daily brief")).toBeInTheDocument();
    expect(within(upcoming).queryByText("overdue")).toBeNull();
    expect(within(upcoming).queryByText("Lobby daily insights")).toBeNull();
    expect(within(screen.getByRole("region", { name: "Running" })).queryByText("daily brief")).toBeNull();
  });

  it("puts the clock first and the profile as a trailing tag on an upcoming run", () => {
    mount();
    const upcoming = screen.getByRole("region", { name: "Upcoming" });
    const row = within(upcoming).getByText("daily brief").closest("button");
    expect(row.children[0].textContent).toMatch(/\d{1,2}:\d{2}/);
    expect(row.children[2]).toHaveTextContent("doc");
    const running = screen.getByRole("region", { name: "Running" });
    expect(within(running).getByText("deploy summary")).toBeInTheDocument();
    expect(within(running).getByText(/^alpi · 42s|^alpi · now|^alpi · 0m/)).toBeInTheDocument();
  });

  it("leads every row with the profile's object", () => {
    mount({ shapeByProfile: { builder: "squircle", doc: "heart", alpi: "twin" }, accentByProfile: { builder: "#3ac9f3", doc: "#f36a8a" } });
    const shapes = [...document.querySelectorAll("[data-shape]")].map((n) => n.dataset.shape);
    expect(shapes).toEqual(expect.arrayContaining(["squircle", "heart", "honeycomb"]));
    expect(document.querySelector("[data-shape='squircle']").dataset.state).toBe("idle");
    expect(document.querySelector("[data-shape='twin']").dataset.mark).toMatch(/^alpi-twin/);
  });

  it("paints the word failed red and the rest of the meta line plain", () => {
    mount();
    const failed = screen.getAllByText(/^failed /);
    expect(failed.length).toBe(2);
    expect(failed.every((n) => n.dataset.tone === "danger")).toBe(true);
    const meta = failed[1].parentElement;
    expect(meta.textContent).toMatch(/^failed 50m ago · last ok 1d ago$/);
    expect(meta.dataset.tone).toBeUndefined();
  });

  it("Review hands the request to the approval flow and closes the panel", () => {
    const props = mount();
    fireEvent.click(screen.getByRole("button", { name: "Review" }));
    expect(props.onReview).toHaveBeenCalledWith(ACTIVITY.needs_you[0]);
    expect(props.onClose).toHaveBeenCalled();
  });

  it("opens the running session and workgroup", () => {
    const props = mount();
    const running = screen.getByRole("region", { name: "Running" });
    fireEvent.click(within(running).getByText("deploy summary"));
    expect(props.onOpenSession).toHaveBeenCalledWith("alpi", "s1");
    fireEvent.click(within(running).getByText("launch-crew · #analyze"));
    expect(props.onOpenWorkgroup).toHaveBeenCalledWith("alpi", "wg1");
    expect(within(running).getByText(/phase 2 of 4/)).toBeInTheDocument();
  });

  it("opens each running job by its own id instead of opening an empty chat", () => {
    const onOpenJob = vi.fn();
    const props = mount({ onOpenJob, activity: {
      needs_you: [], scheduled: [], running: [
        { kind: "turn", profile: "doc", job_id: "j1", title: "First job", source: "schedule" },
        { kind: "turn", profile: "doc", job_id: "j2", title: "Second job", source: "schedule" },
      ],
    } });
    fireEvent.click(screen.getByText("First job"));
    fireEvent.click(screen.getByText("Second job"));
    expect(onOpenJob.mock.calls).toEqual([["doc", "j1"], ["doc", "j2"]]);
    expect(props.onOpenSession).not.toHaveBeenCalled();
  });

  it("opens an upcoming job, and the profile when the host has no job route", () => {
    const props = mount();
    fireEvent.click(screen.getByText("daily brief"));
    expect(props.onOpenJob).toHaveBeenCalledWith("doc", "j1");
    expect(props.onClose).toHaveBeenCalled();
    const bare = mount({ onOpenJob: undefined });
    fireEvent.click(screen.getAllByText("daily brief").at(-1));
    expect(bare.onOpenProfile).toHaveBeenCalledWith("doc");
  });
});

describe("ActivityPanel filters", () => {
  it("shows counts on five chips in a radiogroup", () => {
    mount();
    const group = screen.getByRole("radiogroup", { name: "Filter activity" });
    const chips = within(group).getAllByRole("radio");
    expect(chips.map((c) => c.textContent)).toEqual(["All8", "Needs you1", "To fix4", "Running2", "Upcoming1"]);
    expect(radio("All")).toHaveAttribute("aria-checked", "true");
    expect(radio("To fix").querySelector("[data-tone='danger']")).not.toBeNull();
  });

  it("narrows the list to one section", () => {
    mount();
    fireEvent.click(radio("Running"));
    expect(screen.getAllByRole("region").map((r) => r.getAttribute("aria-label"))).toEqual(["Running"]);
    fireEvent.click(radio("Upcoming"));
    expect(screen.getAllByRole("region").map((r) => r.getAttribute("aria-label"))).toEqual(["Upcoming"]);
    fireEvent.click(radio("All"));
    expect(screen.getAllByRole("region")).toHaveLength(4);
  });

  it("walks the chips with the arrow keys, Home and End, wrapping, with one tab stop", () => {
    mount();
    const stops = () => screen.getAllByRole("radio").filter((r) => r.tabIndex === 0);
    expect(stops()).toHaveLength(1);
    fireEvent.keyDown(radio("All"), { key: "ArrowRight" });
    expect(radio("Needs you")).toHaveAttribute("aria-checked", "true");
    expect(document.activeElement).toBe(radio("Needs you"));
    fireEvent.keyDown(radio("Needs you"), { key: "ArrowLeft" });
    fireEvent.keyDown(radio("All"), { key: "ArrowLeft" });
    expect(radio("Upcoming")).toHaveAttribute("aria-checked", "true");
    fireEvent.keyDown(radio("Upcoming"), { key: "ArrowRight" });
    expect(radio("All")).toHaveAttribute("aria-checked", "true");
    fireEvent.keyDown(radio("All"), { key: "End" });
    expect(radio("Upcoming")).toHaveAttribute("aria-checked", "true");
    fireEvent.keyDown(radio("Upcoming"), { key: "Home" });
    expect(radio("All")).toHaveAttribute("aria-checked", "true");
    expect(stops()).toHaveLength(1);
  });

  it("says what is empty under a filter once the chosen kind has emptied", () => {
    const view = mount().view;
    fireEvent.click(radio("To fix"));
    const props = { open: true, onClose: vi.fn(), canRetry: false, onReview: vi.fn(), onOpenSession: vi.fn(), onOpenWorkgroup: vi.fn(), onOpenProfile: vi.fn(), onOpenJob: vi.fn() };
    view.rerender(<ActivityPanel {...props} activity={{ needs_you: [], running: [ACTIVITY.running[0]], scheduled: [ACTIVITY.scheduled[0]] }} />);
    expect(screen.getByText("Nothing to fix")).toBeInTheDocument();
    expect(radio("To fix")).toHaveAttribute("aria-checked", "true");
    expect(radio("All")).toBeInTheDocument();
    fireEvent.click(radio("All"));
    expect(screen.getAllByRole("radio").map((c) => c.textContent)).toEqual(["All2", "Running1", "Upcoming1"]);
  });

  it("shows only the chips that have entries, and none when one kind holds everything", () => {
    mount({ activity: { needs_you: [], running: [ACTIVITY.running[0]], scheduled: [ACTIVITY.scheduled[0]] } });
    expect(screen.getAllByRole("radio").map((c) => c.textContent)).toEqual(["All2", "Running1", "Upcoming1"]);
  });

  it("moves with the arrow keys over the visible chips only", () => {
    mount({ activity: { needs_you: [], running: [ACTIVITY.running[0]], scheduled: [ACTIVITY.scheduled[0]] } });
    fireEvent.keyDown(radio("All"), { key: "ArrowRight" });
    expect(radio("Running")).toHaveAttribute("aria-checked", "true");
    fireEvent.keyDown(radio("Running"), { key: "ArrowRight" });
    expect(radio("Upcoming")).toHaveAttribute("aria-checked", "true");
    fireEvent.keyDown(radio("Upcoming"), { key: "ArrowRight" });
    expect(radio("All")).toHaveAttribute("aria-checked", "true");
    fireEvent.keyDown(radio("All"), { key: "ArrowLeft" });
    expect(radio("Upcoming")).toHaveAttribute("aria-checked", "true");
  });

  it("drops the whole chip row when only upcoming runs exist", () => {
    mount({ activity: { needs_you: [], running: [], scheduled: [ACTIVITY.scheduled[0]] } });
    expect(screen.queryByRole("radiogroup")).toBeNull();
  });
});

describe("ActivityPanel empty states", () => {
  it("titles a scheduled job's request after the job and says until when it waits", () => {
    const parked = { kind: "approval", request_id: "p1", profile: "builder", title: "rm -rf dist", ts: now, timeout_s: 86_400, parked: true, job_title: "Weekly invoices" };
    const props = mount({ activity: { needs_you: [parked], running: [], scheduled: [] } });
    expect(screen.getByText("Weekly invoices wants to run a command")).toBeInTheDocument();
    expect(screen.getByText(/builder · waits until tomorrow \d\d:\d\d/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Review" }));
    expect(props.onReview).toHaveBeenCalledWith(parked);
  });

  it.each([[10, "today"], [23, "tomorrow"]])("names the next run two hours after %i:00 as %s", (hour, day) => {
    vi.useFakeTimers({ toFake: ["Date"] });
    try {
      vi.setSystemTime(new Date(2026, 0, 15, hour));
      const scheduled = [{ ...ACTIVITY.scheduled[0], next_fire: future(7200) }];
      mount({ activity: { needs_you: [], running: [ACTIVITY.running[0]], scheduled } });
      expect(screen.getByText(new RegExp(`^Nothing needs you · next daily brief, ${day} `))).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("says only that nothing needs you when no run is upcoming", () => {
    mount({ activity: { needs_you: [], running: [ACTIVITY.running[0]], scheduled: [] } });
    expect(screen.getByText("Nothing needs you now")).toBeInTheDocument();
  });

  it("does not say it while something needs you or fails", () => {
    mount();
    expect(screen.queryByText(/^Nothing needs you/)).toBeNull();
  });

  it("says so when nothing is going on, without filters", () => {
    mount({ activity: { needs_you: [], running: [], scheduled: [] } });
    expect(screen.getByText(/Nothing running/)).toBeInTheDocument();
    expect(screen.queryByRole("radiogroup")).toBeNull();
    const mark = screen.getByRole("status").querySelector("[data-shape]");
    expect(mark).toHaveAttribute("data-shape", "twin");
    expect(mark).toHaveAttribute("data-state", "idle");
  });

  it("draws no hero mark while something is going on", () => {
    mount();
    expect(screen.queryByRole("status")).toBeNull();
    expect([...document.querySelectorAll("[data-shape]")].filter((el) => el.style.width === "72px")).toHaveLength(0);
  });

  it("draws no mark before the first answer has landed", () => {
    mount({ activity: null });
    expect(screen.getByRole("status").querySelector("[data-shape]")).toBeNull();
  });
});

describe("ActivityPanel failing groups", () => {
  it("groups per profile, newest first, with count and latest time", () => {
    mount();
    const failing = screen.getByRole("region", { name: "To fix" });
    const names = within(failing).getAllByRole("button", { name: /job/ }).map((b) => b.textContent);
    expect(names[0]).toMatch(/^sentinel2 jobs10m ago$/);
    expect(names[1]).toMatch(/^agora1 job6h ago$/);
    expect(names[2]).toMatch(/^pulse1 job8h ago$/);
  });

  it("expands the first group only and drops the profile from the job titles", () => {
    mount();
    const failing = screen.getByRole("region", { name: "To fix" });
    const [first, second] = within(failing).getAllByRole("button", { name: /job/ });
    expect(first).toHaveAttribute("aria-expanded", "true");
    expect(second).toHaveAttribute("aria-expanded", "false");
    expect(within(failing).getByText("#force-review watch")).toBeInTheDocument();
    expect(within(failing).getByText("PR review")).toBeInTheDocument();
    expect(within(failing).queryByText("knowledge refresh")).toBeNull();
  });

  it("toggles a group as a button with aria-expanded", () => {
    mount();
    const failing = screen.getByRole("region", { name: "To fix" });
    const second = () => within(failing).getAllByRole("button", { name: /job/ })[1];
    fireEvent.click(second());
    expect(second()).toHaveAttribute("aria-expanded", "true");
    expect(within(failing).getByText("knowledge refresh")).toBeInTheDocument();
    fireEvent.click(second());
    expect(within(failing).queryByText("knowledge refresh")).toBeNull();
    const first = within(failing).getAllByRole("button", { name: /job/ })[0];
    expect(first.tagName).toBe("BUTTON");
    expect(first.getAttribute("aria-controls")).toBeTruthy();
    fireEvent.click(first);
    expect(first).toHaveAttribute("aria-expanded", "false");
  });

  it("opens a failing job from its row and from Open", () => {
    const props = mount();
    fireEvent.click(screen.getByText("#force-review watch"));
    expect(props.onOpenJob).toHaveBeenLastCalledWith("sentinel", "b");
    const row = screen.getByText("PR review").closest("li");
    fireEvent.click(within(row).getByRole("button", { name: "Open" }));
    expect(props.onOpenJob).toHaveBeenLastCalledWith("sentinel", "a");
  });

  it("puts the long list behind collapsed groups", () => {
    const many = Array.from({ length: 40 }, (_, i) => fail(`p${i % 8}`, `j${i}`, `Job number ${i} with a very long title that has to be cut with an ellipsis and a tooltip`, 100 + i));
    mount({ activity: { needs_you: [], running: [], scheduled: many } });
    const failing = screen.getByRole("region", { name: "To fix" });
    expect(within(failing).getAllByRole("button", { name: /jobs?/ })).toHaveLength(8);
    expect(within(failing).getAllByRole("listitem").filter((li) => li.dataset.nested !== undefined)).toHaveLength(5);
    const title = screen.getAllByText(/very long title/)[0];
    expect(title).toHaveAttribute("title", expect.stringContaining("very long title"));
    expect(screen.getByText("To fix · 40")).toBeInTheDocument();
  });
});

describe("ActivityPanel retry", () => {
  it("retries one job without closing the panel", async () => {
    const props = mount();
    const row = screen.getByText("PR review").closest("li");
    fireEvent.click(within(row).getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(props.onRetry).toHaveBeenCalledWith("sentinel", "a"));
    expect(props.onClose).not.toHaveBeenCalled();
  });

  it("hides Retry and Retry all for a member", () => {
    mount({ canRetry: false });
    expect(screen.queryByRole("button", { name: "Retry" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Retry all" })).toBeNull();
    expect(screen.getAllByRole("button", { name: "Open" }).length).toBeGreaterThan(0);
  });

  it("hides Retry when the host gives no way to fire", () => {
    mount({ onRetry: null });
    expect(screen.queryByRole("button", { name: "Retry all" })).toBeNull();
  });

  it.each(["forbidden", "-32601 method not found"])("hides Retry for good once the daemon answers %s", async (reason) => {
    const onRetry = vi.fn(async () => { throw new Error(reason); });
    mount({ onRetry });
    const row = screen.getByText("PR review").closest("li");
    fireEvent.click(within(row).getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Retry" })).toBeNull());
    expect(screen.queryByRole("button", { name: "Retry all" })).toBeNull();
  });

  it("asks before retrying all, then fires every failing job in order", async () => {
    const props = mount();
    fireEvent.click(screen.getByRole("button", { name: "Retry all" }));
    expect(props.onRetry).not.toHaveBeenCalled();
    expect(screen.getByText("Retry 4 jobs?")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("button", { name: "Retry all" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry all" }));
    fireEvent.click(within(screen.getByText(/^Retry \d+ jobs?\?$/).parentElement).getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(props.onRetry).toHaveBeenCalledTimes(4));
    expect(props.onRetry.mock.calls.map((c) => c[1])).toEqual(["b", "a", "d", "c"]);
  });

  it("stops retrying all at the first forbidden answer", async () => {
    const onRetry = vi.fn(async () => { throw new Error("forbidden"); });
    mount({ onRetry });
    fireEvent.click(screen.getByRole("button", { name: "Retry all" }));
    fireEvent.click(within(screen.getByText(/^Retry \d+ jobs?\?$/).parentElement).getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Retry all" })).toBeNull());
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});

describe("ActivityPanel iconography", () => {
  it("heads the panel with the shared Activity role glyph", () => {
    render(<ActivityPanel open onClose={vi.fn()} activity={{ needs_you: [], running: [], scheduled: [] }} />);
    expect(screen.getByText("Activity").parentElement.querySelector("svg").getAttribute("data-icon")).toBe(ICON_ROLES.activity);
  });

  it("draws a running workgroup neutral with only its current phase's cell in the hub's colour", () => {
    mount({ accentByProfile: { alpi: "#3899e2" } });
    const running = screen.getByRole("region", { name: "Running" });
    const glyph = within(running).getByText("launch-crew · #analyze").closest("button").querySelector("[data-shape]");
    expect(glyph.dataset.shape).toBe("honeycomb");
    expect(glyph.dataset.state).toBe("running");
    expect([...glyph.querySelectorAll("[data-cell]")].map((c) => c.getAttribute("fill"))).toEqual(["var(--wg-lit)", "none", "none"]);
    expect(glyph.style.getPropertyValue("--wg-lit-light")).toBe(nameTone("#3899e2", palettes.light.bgPane));
    expect([...glyph.querySelectorAll("[data-cell]")].map((c) => c.getAttribute("stroke"))).toEqual([null, "var(--ink-3)", "var(--ink-3)"]);
  });
});

describe("ActivityPanel workgroup hub colour", () => {
  const member = (extra) => ({ needs_you: [], scheduled: [], running: [{ kind: "workgroup", profile: "alice", workgroup_id: "wg1", name: "crew", phase: "fetch", phases_done: 0, phases_total: 3, ...extra }] });
  const glyphOf = () => within(screen.getByRole("region", { name: "Running" })).getByText("crew · #fetch").closest("button").querySelector("[data-shape]");

  it("lights a joined workgroup in its hub's colour, never the local member's", () => {
    mount({ activity: member({ hub_id: "doc" }), accentByProfile: { alice: "#f36a8a", doc: "#2cb3b5" } });
    const glyph = glyphOf();
    expect(glyph.style.getPropertyValue("--wg-lit-light")).toBe(nameTone("#2cb3b5", palettes.light.bgPane));
    expect(glyph.outerHTML).not.toContain(nameTone("#f36a8a", palettes.light.bgPane));
  });

  it.each([[{ hub_id: "remote-hub" }], [{}]])("falls back to the brand ink when the hub is not on this device (%j)", (extra) => {
    mount({ activity: member(extra), accentByProfile: { alice: "#f36a8a" } });
    const glyph = glyphOf();
    expect(glyph.querySelector("[data-lead]").getAttribute("fill")).toBe("var(--accent)");
    expect(glyph.style.getPropertyValue("--wg-lit-light")).toBe("");
  });
});

describe("ActivityPanel upcoming by day", () => {
  const run = (i, s) => ({ profile: "doc", job_id: `j${i}`, title: `run ${i}`, next_fire: future(s), last_run_status: "ok" });
  const many = (n) => Array.from({ length: n }, (_, i) => run(i, 600 + i * 60));

  it("groups runs under a day heading with the day's count", () => {
    mount({ activity: { needs_you: [], running: [], scheduled: [run(1, 600), run(2, 700), run(3, 3 * 86400)] } });
    const headings = screen.getAllByRole("heading", { level: 4 }).map((h) => h.textContent);
    expect(headings.length).toBeGreaterThanOrEqual(2);
    expect(headings[0]).toMatch(/^(Today|Tomorrow) · \d+$/);
    expect(headings.at(-1)).toMatch(/ · 1$/);
  });

  it("shows ten runs and reveals the rest behind Show more", () => {
    mount({ activity: { needs_you: [], running: [], scheduled: many(14) } });
    const upcoming = screen.getByRole("region", { name: "Upcoming" });
    expect(within(upcoming).getAllByRole("button", { name: /run \d+/ })).toHaveLength(10);
    expect(screen.getByText("Upcoming · 14")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Show 4 more" }));
    expect(within(upcoming).getAllByRole("button", { name: /run \d+/ })).toHaveLength(14);
    expect(screen.queryByRole("button", { name: /^Show \d+ more/ })).toBeNull();
  });

  it("has no Show more at ten runs or fewer", () => {
    mount({ activity: { needs_you: [], running: [], scheduled: many(10) } });
    expect(screen.queryByRole("button", { name: /^Show \d+ more/ })).toBeNull();
  });

  it("folds back to ten runs after the panel closes and reopens", () => {
    const first = mount({ activity: { needs_you: [], running: [], scheduled: many(14) } });
    fireEvent.click(screen.getByRole("button", { name: "Show 4 more" }));
    const props = { onClose: vi.fn(), canRetry: false, onReview: vi.fn(), onOpenSession: vi.fn(), onOpenWorkgroup: vi.fn(), onOpenProfile: vi.fn(), onOpenJob: vi.fn(), activity: { needs_you: [], running: [], scheduled: many(14) } };
    first.view.rerender(<ActivityPanel {...props} open={false} />);
    first.view.rerender(<ActivityPanel {...props} open />);
    expect(screen.getByRole("button", { name: "Show 4 more" })).toBeInTheDocument();
  });
});
