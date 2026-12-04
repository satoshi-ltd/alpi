import { useCallback, useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";

const RECORDER_TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];
export const MAX_RECORDING_MS = 5 * 60 * 1000;
export const NO_SPEECH = "No speech heard";

export function recorderType(Recorder = globalThis.MediaRecorder) {
  if (!Recorder?.isTypeSupported) return "";
  return RECORDER_TYPES.find((t) => Recorder.isTypeSupported(t)) ?? "";
}

export async function blobToBase64(blob) {
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(binary);
}

export function useDictation({ profile, connectionId = null, onText, onError }) {
  const [available, setAvailable] = useState(false);
  const [state, setState] = useState("idle");
  const [seconds, setSeconds] = useState(0);
  const [heard, setHeard] = useState(0);
  const session = useRef(null);
  const pending = useRef(null);
  const epoch = useRef(0);
  const level = useRef(0);
  const latest = useRef({ onText, onError });
  latest.current = { onText, onError };

  useEffect(() => {
    let cancelled = false;
    setAvailable(false);
    if (!profile || !globalThis.navigator?.mediaDevices?.getUserMedia || !globalThis.MediaRecorder) return undefined;
    invoke("transcribe_status", { profile, connectionId: connectionId ?? null })
      .then((r) => { if (!cancelled) setAvailable(!!r?.available); })
      .catch(() => { if (!cancelled) setAvailable(false); });
    return () => { cancelled = true; };
  }, [profile, connectionId]);

  const release = useCallback(() => {
    const s = session.current;
    session.current = null;
    if (!s) return;
    cancelAnimationFrame(s.frame);
    clearInterval(s.clock);
    clearTimeout(s.limit);
    s.stream.getTracks().forEach((t) => t.stop());
    s.audio?.close?.().catch?.(() => {});
    level.current = 0;
  }, []);

  // Anything in flight belongs to the epoch it started in; bumping it orphans a pending start, recording or transcript.
  const abandon = useCallback(() => {
    epoch.current += 1;
    pending.current = null;
    const s = session.current;
    if (s) {
      s.discard = true;
      if (s.recorder.state === "recording") s.recorder.stop();
      release();
    }
    setState("idle");
  }, [release]);

  useEffect(() => abandon, [abandon, profile, connectionId]);

  const finish = useCallback(async (blob, mime, born) => {
    const run = {};
    pending.current = run;
    setState("transcribing");
    const live = () => pending.current === run && epoch.current === born;
    try {
      const data = await blobToBase64(blob);
      const out = await invoke("transcribe_audio", { profile, mime, dataBase64: data, connectionId: connectionId ?? null });
      if (!live()) return;
      const text = String(out?.text ?? "").trim();
      if (text) {
        latest.current.onText?.(text);
        setHeard((n) => n + 1);
      } else latest.current.onError?.(NO_SPEECH);
    } catch (e) {
      if (live()) latest.current.onError?.(e);
    } finally {
      if (live()) {
        pending.current = null;
        setState("idle");
      }
    }
  }, [profile, connectionId]);

  const start = useCallback(async () => {
    if (session.current || state !== "idle") return;
    const born = epoch.current;
    setState("starting");
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (e) {
      if (epoch.current === born) {
        setState("idle");
        latest.current.onError?.(e);
      }
      return;
    }
    if (epoch.current !== born || session.current) {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }
    const mime = recorderType();
    let recorder;
    try {
      recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
    } catch (e) {
      stream.getTracks().forEach((t) => t.stop());
      if (epoch.current !== born) return;
      setState("idle");
      latest.current.onError?.(e);
      return;
    }
    const chunks = [];
    const s = { stream, recorder, frame: 0, clock: 0, limit: 0, audio: null, discard: false };
    recorder.ondataavailable = (e) => { if (e.data?.size) chunks.push(e.data); };
    recorder.onstop = () => {
      const type = (recorder.mimeType || mime || "audio/webm").split(";")[0];
      if (session.current === s) release();
      if (s.discard || epoch.current !== born) return;
      finish(new Blob(chunks, { type }), type, born);
    };
    try {
      const Ctx = globalThis.AudioContext || globalThis.webkitAudioContext;
      if (Ctx) {
        const audio = new Ctx();
        audio.resume?.().catch?.(() => {});
        const analyser = audio.createAnalyser();
        analyser.fftSize = 512;
        audio.createMediaStreamSource(stream).connect(analyser);
        const buf = new Uint8Array(analyser.fftSize);
        const tick = () => {
          analyser.getByteTimeDomainData(buf);
          let peak = 0;
          for (const v of buf) peak = Math.max(peak, Math.abs(v - 128));
          level.current = Math.min(1, peak / 64);
          s.frame = requestAnimationFrame(tick);
        };
        s.audio = audio;
        s.frame = requestAnimationFrame(tick);
      }
    } catch {
      level.current = 0;
    }
    const began = Date.now();
    setSeconds(0);
    s.clock = setInterval(() => setSeconds(Math.floor((Date.now() - began) / 1000)), 250);
    s.limit = setTimeout(() => { if (recorder.state === "recording") recorder.stop(); }, MAX_RECORDING_MS);
    session.current = s;
    recorder.start();
    setState("listening");
  }, [state, release, finish]);

  const stop = useCallback(() => {
    const r = session.current?.recorder;
    if (r && r.state === "recording") r.stop();
  }, []);

  const toggle = useCallback(() => (state === "listening" ? stop() : start()), [state, start, stop]);

  return { available, state, seconds, level, heard, toggle, cancel: abandon };
}
