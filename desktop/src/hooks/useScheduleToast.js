import { useEffect } from "react";
import { buildScheduleToast } from "../../../common/scheduleToast.mjs";
import { subscribeDaemonEvent } from "../lib/daemon-bus.js";
import { classifyDaemonPayload } from "../lib/daemon-frame.js";
import { useNotify } from "../primitives/Notification.jsx";

export function useScheduleToast(activeConnectionId) {
  const notify = useNotify();
  useEffect(() => subscribeDaemonEvent((event) => {
    const payload = event?.payload ?? {};
    if (classifyDaemonPayload(payload, activeConnectionId) !== "live") return;
    const frame = payload.frame ?? payload;
    const toast = buildScheduleToast(frame?.event, frame?.data);
    if (toast) notify(toast);
  }), [notify, activeConnectionId]);
}
