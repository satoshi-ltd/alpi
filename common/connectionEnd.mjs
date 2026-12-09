export const END_PRESET_DAYS = [1, 7, 30, 90];

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DAY_MS = 86400000;

export function supportsConnectionEnd(rows) {
  return Array.isArray(rows) && rows.some((row) => row && Object.prototype.hasOwnProperty.call(row, "expires_at"));
}

export function endAfterDays(days, now = Date.now()) {
  const end = new Date(now);
  end.setDate(end.getDate() + days);
  end.setHours(23, 59, 59, 0);
  return Math.floor(end.getTime() / 1000);
}

export function shortDate(epochSeconds) {
  const date = new Date(epochSeconds * 1000);
  return `${date.getDate()} ${MONTHS[date.getMonth()]}`;
}

function startOfDay(ms) {
  const day = new Date(ms);
  day.setHours(0, 0, 0, 0);
  return day.getTime();
}

export function connectionEnd(expiresAt, now = Date.now(), expired = false) {
  const end = Number(expiresAt);
  if (!end) return null;
  const date = shortDate(end);
  if (expired === true || end * 1000 <= now) return { text: `ended ${date}`, tone: "ended", date, ended: true };
  const days = Math.round((startOfDay(end * 1000) - startOfDay(now)) / DAY_MS);
  if (days <= 0) return { text: "ends today", tone: "warning", date, ended: false };
  if (days === 1) return { text: "ends tomorrow", tone: "warning", date, ended: false };
  return { text: `ends in ${days} days`, tone: "quiet", date, ended: false };
}

export function endChoices(now = Date.now()) {
  return [
    { value: "never", label: "Never", detail: "until you disable or delete it", expiresAt: null },
    ...END_PRESET_DAYS.map((days) => {
      const expiresAt = endAfterDays(days, now);
      return { value: String(days), label: `In ${days} day${days === 1 ? "" : "s"}`, detail: shortDate(expiresAt), expiresAt };
    }),
  ];
}
