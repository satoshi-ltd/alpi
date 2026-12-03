import { useState } from "react";
import { invoke } from "@tauri-apps/api/core";

import { useNotify } from "../../../primitives/Notification.jsx";
import ConfirmDelete from "../../../primitives/ConfirmDelete.jsx";
import { Button } from "../../../primitives/index.js";
import { updateHint } from "../../../../../common/updateHint.mjs";
import { toastFailed } from "../../../../../common/toastSpec.mjs";

export function DaemonField({ connectionId, selfUpdate = true }) {
  const notify = useNotify();
  const [busy, setBusy] = useState(null);
  const [confirming, setConfirming] = useState(false);

  async function restart() {
    if (busy) return;
    setBusy("restart");
    try {
      await invoke("daemon_restart", { connectionId });
      notify("Daemon restarting…");
    } catch (e) {
      notify(toastFailed("Couldn’t restart the daemon", e));
    } finally {
      setBusy(null);
    }
  }

  async function update() {
    if (busy) return;
    setBusy("update");
    try {
      const res = await invoke("daemon_update", { connectionId });
      if (res?.updated) {
        notify({ title: `Updating to v${res.latest}`, hint: "The daemon is restarting" });
      } else if (res?.reason === "up-to-date") {
        notify({ title: "Already on the latest version", hint: `v${res.current}` });
      } else if (res?.reason === "manual") {
        notify({
          title: "Can’t update this installation itself",
          hint: updateHint(res.installer, res.latest),
          kind: "warning",
          persistent: true,
        });
      } else {
        notify(toastFailed("Couldn’t update the daemon", res?.reason || "unknown reason"));
      }
    } catch (e) {
      notify(toastFailed("Couldn’t update the daemon", e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <span className="row row-gap">
      {selfUpdate && (
        <Button onClick={update} disabled={!!busy} variant="ghost" size="sm">
          {busy === "update" ? "Updating…" : "Update alpi"}
        </Button>
      )}
      <Button onClick={() => setConfirming(true)} disabled={!!busy} variant="ghost" size="sm">
        {busy === "restart" ? "Restarting…" : "Restart daemon"}
      </Button>
      <ConfirmDelete
        open={confirming}
        onClose={() => setConfirming(false)}
        onConfirm={restart}
        title="Restart the daemon?"
        consequence="Every connected client briefly loses its socket; agent loops mid-turn stop and resume on next request."
        typeToConfirm="restart"
        confirmLabel="Restart"
      />
    </span>
  );
}
