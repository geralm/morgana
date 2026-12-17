import { useEffect, useRef, useState } from "react";
import { useI18n } from "../shared/i18n/I18n";
import { Icon } from "../shared/Icon";

const AUDIO = "audio/webm,audio/ogg,audio/mp4,audio/x-m4a,audio/mpeg,audio/wav,audio/x-wav,.webm,.ogg,.m4a,.mp3,.wav";

/** Voice notes (FR-CAP-2, frontend.md §4). The microphone is used only in a secure context (HTTPS or localhost);
 * elsewhere the browser refuses it, so the button becomes "Upload audio" with the HTTPS hint (A23). Without a
 * transcription provider the button is disabled with the reason (A22). A finished note is sent at once. */
export function VoiceButton({ available, busy, onAudio }: {
  available: boolean;
  busy: boolean;
  onAudio: (file: File) => void;
}) {
  const i18n = useI18n();
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [denied, setDenied] = useState(false);
  const recorder = useRef<MediaRecorder | null>(null);
  const upload = useRef<HTMLInputElement>(null);
  const canRecord = window.isSecureContext && typeof MediaRecorder !== "undefined" && !!navigator.mediaDevices;

  useEffect(() => {
    if (!recording) return;
    const timer = window.setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => window.clearInterval(timer);
  }, [recording]);

  useEffect(() => () => recorder.current?.stream.getTracks().forEach((t) => t.stop()), []);

  async function start() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const type = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"].find((t) => MediaRecorder.isTypeSupported(t));
      const rec = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => e.data.size > 0 && chunks.push(e.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const mime = (rec.mimeType || "audio/webm").split(";")[0]!;
        const extension = mime.includes("mp4") ? "m4a" : mime.includes("ogg") ? "ogg" : "webm";
        onAudio(new File(chunks, `voice-note.${extension}`, { type: mime }));
      };
      recorder.current = rec;
      rec.start();
      setDenied(false);
      setSeconds(0);
      setRecording(true);
    } catch {
      setDenied(true);
    }
  }

  function stop() {
    recorder.current?.stop();
    recorder.current = null;
    setRecording(false);
  }

  if (!available) {
    return (
      <button type="button" className="icon" disabled aria-label={i18n.t("voice.disabled")} title={i18n.t("voice.disabled")}><Icon name="mic" /></button>
    );
  }
  if (canRecord && !denied) {
    return recording ? (
      <button type="button" className="icon recording" onClick={stop} aria-label={i18n.t("voice.stop")}
        title={i18n.t("voice.stop")}>
        <Icon name="stop" /><span className="sr-only">{i18n.t("voice.recording", { seconds })}</span>
        <span aria-hidden="true" className="rec-time">{seconds}s</span>
      </button>
    ) : (
      <button type="button" className="icon" disabled={busy} onClick={() => void start()}
        aria-label={i18n.t("voice.record")} title={i18n.t("voice.record")}><Icon name="mic" /></button>
    );
  }
  return (
    <>
      <input ref={upload} type="file" accept={AUDIO} hidden onChange={(e) => {
        const file = e.target.files?.[0];
        if (file) onAudio(file);
        e.target.value = "";
      }} />
      <button type="button" className="icon" disabled={busy} onClick={() => upload.current?.click()}
        aria-label={i18n.t("voice.upload")} title={denied ? i18n.t("voice.denied") : i18n.t("voice.insecure")}><Icon name="upload" /></button>
    </>
  );
}

/** The hint shown under the composer when recording is not possible here (A23). */
export function VoiceHint({ available }: { available: boolean }) {
  const i18n = useI18n();
  const canRecord = window.isSecureContext && typeof MediaRecorder !== "undefined" && !!navigator.mediaDevices;
  if (!available || canRecord) return null;
  return <p className="muted hint voice-hint">{i18n.t("voice.upload")}: {i18n.t("voice.insecure")}</p>;
}
