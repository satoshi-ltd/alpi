export const UNREADABLE_KIND = "command could not be checked";
export const SKIP_QUESTION = "User cancelled clarification.";

const pad = (n) => String(n).padStart(2, "0");
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const startOfDay = (ms) => new Date(ms).setHours(0, 0, 0, 0);

export function clockAt(ms) {
  const at = new Date(ms);
  return `${pad(at.getHours())}:${pad(at.getMinutes())}`;
}

export function waitsUntil(ms, nowMs = Date.now()) {
  if (!Number.isFinite(ms)) return "";
  const days = Math.round((startOfDay(ms) - startOfDay(nowMs)) / 86_400_000);
  if (days <= 0) return clockAt(ms);
  return days === 1 ? `tomorrow ${clockAt(ms)}` : `${DAYS[new Date(ms).getDay()]} ${clockAt(ms)}`;
}

function seconds(value) {
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  const ms = Date.parse(value ?? "");
  return Number.isNaN(ms) ? null : ms / 1000;
}

export function requestTiming(req) {
  const asked = seconds(req?.ts);
  return {
    askedAt: asked === null ? null : asked * 1000,
    deadline: asked === null || typeof req?.timeout_s !== "number" ? null : (asked + Math.max(0, req.timeout_s)) * 1000,
  };
}

export function parkedFields(req) {
  return { parked: req?.parked === true, job_title: String(req?.job_title ?? "").trim(), askedAt: requestTiming(req).askedAt };
}

// Without `grants` the daemon is older, and there a session answer covered every profile: only the saved one is offered.
export function standingAnswers(req) {
  if (Array.isArray(req?.grants)) return ["session", "always"].filter((answer) => req.grants.includes(answer));
  return req?.pattern && req.pattern !== UNREADABLE_KIND ? ["always"] : [];
}

export function standingCopy(answer, { profile, manages = true, listed = true }) {
  if (answer === "session") return { value: answer, label: "Until alpi restarts", hint: "then it asks again" };
  const back = !listed ? "it is saved in config.yaml"
    : manages ? `you can take it back in ${profile}’s settings` : `an admin can take it back in ${profile}’s settings`;
  return { value: answer, label: "From now on", hint: back };
}

export function askReason(pattern) {
  if (!pattern) return "";
  return pattern === UNREADABLE_KIND ? "alpi could not check this command, so it asks every time." : `alpi asks before any ${pattern}.`;
}

export const stopAsking = (pattern, profile = "") => `Stop asking for any ${pattern}${profile ? ` in ${profile}` : ""}`;

export function askTail(req, question = false) {
  if (req?.parked) return `paused in ${req.job_title || "a scheduled job"}`;
  return question ? "asks" : "wants to run a command";
}

export function parkedNote(req, nowMs = Date.now()) {
  const until = waitsUntil(req?.deadline, nowMs);
  return `${until ? `It waits until ${until}. ` : ""}Your answer starts one more run of ${req?.job_title || "the job"}.`;
}

export function needsTitle(item) {
  const tail = item?.kind === "clarification" ? "has a question" : "wants to run a command";
  if (item?.parked && item.job_title) return `${item.job_title} ${tail}`;
  return item?.title || tail;
}

export function needsWait(item, nowMs = Date.now()) {
  if (!item?.parked) return "";
  const until = waitsUntil(requestTiming(item).deadline, nowMs);
  return until ? `waits until ${until}` : "";
}

export function openRequests(queue, reviewing) {
  const all = queue ?? [];
  return [...all.filter((req) => !req.parked), ...all.filter((req) => req.parked && req.request_id === reviewing)];
}

const SETTLE_MS = 600;

export const NOT_SHOWN = { id: null, since: 0 };

export const shownRequest = (prev, id, nowMs = Date.now()) => (prev.id === id ? prev : { id, since: nowMs });

// A request can appear under a press or a key aimed at what was there before, so its first moments take no answer.
export function justShown(shown, nowMs = Date.now()) {
  const age = nowMs - shown.since;
  return age >= 0 && age < SETTLE_MS;
}

export function runsRows(reply) {
  return (Array.isArray(reply?.entries) ? reply.entries : [])
    .filter((row) => typeof row?.entry === "string" && row.entry)
    .map((row) => ({
      entry: row.entry,
      note: [row.covers === "command" ? "commands that match" : "", row.until_restart ? "until alpi restarts" : ""].filter(Boolean).join(" · "),
    }));
}
