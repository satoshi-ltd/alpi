const text = (value) => (value == null ? "" : String(value)).replace(/\n+/g, " · ").trim();

export const STALE_SCHEDULE_TOAST_MS = 15000;

const JOB_ACTION_FAILED = {
  run: "Couldn’t run the job",
  pause: "Couldn’t pause the job",
  resume: "Couldn’t resume the job",
  delete: "Couldn’t delete the job",
};

export const jobActionFailed = (action) => JOB_ACTION_FAILED[action] || "Couldn’t change the job";

export function buildScheduleToast(event, data) {
  if (event !== "schedule.failed") return null;
  const profile = text(data?.profile);
  const reason = text(data?.body || data?.message);
  if (!text(data?.job_id) && text(data?.title)) {
    const title = text(data.title);
    const said = profile && title.startsWith(`${profile}:`) ? title.slice(profile.length + 1).trim() : title;
    return { title: said.charAt(0).toUpperCase() + said.slice(1), hint: reason, kind: "danger", subject: profile || null };
  }
  const name = text(data?.title) || text(data?.job_id);
  return {
    title: name ? `${name} failed` : "A scheduled job failed",
    hint: reason,
    kind: "danger",
    subject: profile || null,
  };
}
