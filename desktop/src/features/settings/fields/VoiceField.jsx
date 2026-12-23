import { useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import Button from "../../../primitives/Button.jsx";
import Switch from "../../../primitives/Switch.jsx";
import { useNotify } from "../../../primitives/Notification.jsx";
import { Row } from "../primitives.jsx";
import { VoicePicker } from "../../../primitives/index.js";
import { playTts, previewPhraseFor, VOICE_SHORTLIST } from "../../../lib/tts.js";
import styles from "../Settings.module.css";
import { toastFailed } from "../../../../../common/toastSpec.mjs";

export function VoiceField({ profile, onSaved }) {
  const notify = useNotify();
  const [busy, setBusy] = useState(null);
  const voiceId = profile.voice_id ?? "en-US-AriaNeural";

  async function setAutoRead(enabled) {
    try {
      await invoke("voice_set_auto_read", { profile: profile.name, enabled });
    } catch (e) {
      notify(toastFailed("Couldn’t change auto-read", e));
      return false;
    }
    await Promise.resolve(onSaved?.()).catch(() => {});
    return true;
  }

  async function pickVoice(id) {
    setBusy("voice");
    try {
      await invoke("voice_set_voice", { profile: profile.name, voiceId: id });
      await onSaved?.();
    } catch (e) {
      notify(toastFailed("Couldn’t change the voice", e));
    } finally {
      setBusy(null);
    }
  }

  async function testVoice() {
    setBusy("test");
    try {
      await playTts({
        key: `voice-preview:${voiceId}`,
        profile: profile.name,
        voice: voiceId,
        text: previewPhraseFor(voiceId),
        raw: true,
      });
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <Row label="Voice">
        <span className={styles.inlineRow}>
          <VoicePicker
            voices={VOICE_SHORTLIST}
            current={voiceId}
            accent={profile.accent}
            onChange={(id) => {
              if (id !== voiceId) pickVoice(id);
            }}
          />
          <Button
            size="sm"
            onClick={testVoice}
            disabled={!!busy}
            loading={busy === "test"}
            title="play a localized greeting in this voice"
          >
            Test
          </Button>
        </span>
      </Row>
      <Row label="Auto-read replies" keywords="voice" helper="Reads each reply aloud as it arrives, never your messages.">
        <Switch on={!!profile.voice_auto_read} label="Auto-read replies" onChange={setAutoRead} />
      </Row>
    </>
  );
}
