import { useCallback, useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { peakOf, toBase64Pcm } from "./pcm.js";

export const MAX_RECORDING_MS = 5 * 60 * 1000;
export const NO_SPEECH = "No speech heard";
export const PROGRESS_MS = 300;
const SILENT = { final: "", open: "" };

const AudioCtx = () => globalThis.AudioContext || globalThis.webkitAudioContext;

export function canDictate() {
  return !!(globalThis.navigator?.mediaDevices?.getUserMedia && AudioCtx() && globalThis.AudioWorkletNode);
}

export function useDictation({ profile, connectionId = null, onText, onError, onWarning }) {
  const [state, setState] = useState("idle");
  const [seconds, setSeconds] = useState(0);
  const [heard, setHeard] = useState(0);
  const [live, setLive] = useState(SILENT);
  const [progress, setProgress] = useState(0);
  const session = useRef(null);
  const stateRef = useRef("idle");
  const epoch = useRef(0);
  const level = useRef(0);
  const latest = useRef({ onText, onError, onWarning });
  latest.current = { onText, onError, onWarning };

  const move = useCallback((next) => {
    stateRef.current = next;
    setState(next);
  }, []);

  const hush = useCallback((s) => {
    if (!s) return;
    clearInterval(s.clock);
    clearTimeout(s.limit);
    s.stream?.getTracks().forEach((t) => t.stop());
    if (s.tap) s.tap.port.onmessage = null;
    s.audio?.close?.()?.catch?.(() => {});
    level.current = 0;
  }, []);

  // Anything in flight belongs to the epoch it started in; bumping it orphans a download, a recording or a transcript.
  const abandon = useCallback(() => {
    epoch.current += 1;
    const s = session.current;
    session.current = null;
    if (stateRef.current === "preparing") invoke("speech_prepare_cancel").catch(() => {});
    hush(s);
    if (s?.id != null) invoke("dictation_cancel", { id: s.id }).catch(() => {});
    setLive(SILENT);
    move("idle");
  }, [hush, move]);

  useEffect(() => abandon, [abandon, profile, connectionId]);

  const fail = useCallback((born, e) => {
    if (epoch.current !== born) return;
    abandon();
    latest.current.onError?.(e);
  }, [abandon]);

  // One push at a time: the engine must hear the blocks in order, and a slow one only makes the next push bigger.
  const pump = useCallback((s, born) => {
    if (s.pushing || s.id == null || s.blocks.length === 0) return s.pushing;
    const data = toBase64Pcm(s.blocks.splice(0));
    s.pushing = invoke("dictation_push", { id: s.id, data })
      .then((text) => {
        s.pushing = null;
        if (epoch.current !== born) return undefined;
        if (text) setLive({ final: text.final ?? "", open: text.open ?? "" });
        return pump(s, born);
      })
      .catch((e) => {
        s.pushing = null;
        fail(born, e);
      });
    return s.pushing;
  }, [fail]);

  const stop = useCallback(async () => {
    const s = session.current;
    if (!s || stateRef.current !== "listening") return;
    const born = epoch.current;
    move("transcribing");
    hush(s);
    try {
      while (epoch.current === born && (s.pushing || s.blocks.length)) await pump(s, born);
      if (epoch.current !== born) return;
      const out = await invoke("dictation_finish", { id: s.id });
      if (epoch.current !== born) return;
      session.current = null;
      const text = String(out?.text ?? "").trim();
      if (text) {
        latest.current.onText?.(text);
        setHeard((n) => n + 1);
        if (out.warning) latest.current.onWarning?.(out.warning);
      } else latest.current.onError?.(NO_SPEECH);
      setLive(SILENT);
      move("idle");
    } catch (e) {
      fail(born, e);
    }
  }, [fail, hush, move, pump]);

  const prepare = useCallback(async (born) => {
    const plan = await invoke("speech_plan", { locale: globalThis.navigator?.language ?? "" });
    if (epoch.current !== born || !plan?.bytes) return plan?.language;
    setProgress(0);
    move("preparing");
    const poll = setInterval(() => {
      invoke("speech_progress")
        .then((p) => { if (epoch.current === born && p?.total) setProgress(Math.min(1, p.done / p.total)); })
        .catch(() => {});
    }, PROGRESS_MS);
    try {
      await invoke("speech_prepare", { language: plan.language });
    } finally {
      clearInterval(poll);
    }
    return plan.language;
  }, [move]);

  const start = useCallback(async () => {
    if (stateRef.current !== "idle") return;
    const born = epoch.current;
    const alive = () => epoch.current === born;
    const s = { id: null, stream: null, audio: null, tap: null, clock: 0, limit: 0, blocks: [], pushing: null };
    session.current = s;
    setLive(SILENT);
    move("starting");
    try {
      // Built inside the click: a context created after the download would start suspended.
      s.audio = new (AudioCtx())();
      s.audio.resume?.()?.catch?.(() => {});
      const language = await prepare(born);
      if (!alive()) return;
      move("starting");
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!alive()) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      s.stream = stream;
      await s.audio.audioWorklet.addModule("/dictation-worklet.js");
      if (!alive()) return;
      await s.audio.resume?.();
      const id = await invoke("dictation_start", { language, rate: Math.round(s.audio.sampleRate) });
      if (!alive()) {
        invoke("dictation_cancel", { id }).catch(() => {});
        return;
      }
      s.id = id;
      s.tap = new AudioWorkletNode(s.audio, "dictation-tap", { numberOfInputs: 1, numberOfOutputs: 0, channelCount: 1, channelCountMode: "explicit" });
      s.tap.port.onmessage = ({ data }) => {
        level.current = peakOf(data);
        s.blocks.push(data);
        pump(s, born);
      };
      s.audio.createMediaStreamSource(stream).connect(s.tap);
      const began = Date.now();
      setSeconds(0);
      s.clock = setInterval(() => setSeconds(Math.floor((Date.now() - began) / 1000)), 250);
      s.limit = setTimeout(() => stop(), MAX_RECORDING_MS);
      move("listening");
    } catch (e) {
      fail(born, e);
    }
  }, [fail, move, prepare, pump, stop]);

  const toggle = useCallback(() => (stateRef.current === "listening" ? stop() : start()), [start, stop]);

  return { available: !!profile && canDictate(), state, seconds, level, heard, live, progress, toggle, cancel: abandon };
}
