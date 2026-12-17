import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useI18n } from "../shared/i18n/I18n";
import { useMessageText } from "../shared/i18n/MessageText";
import type { ReviewCard } from "../types/api";
import { VoiceButton, VoiceHint } from "./VoiceButton";

const MAX_LENGTH = 4000;
// DL-57: what a message may carry. The server checks again, from the file's bytes.
const MAX_FILES = 10;
const MAX_BYTES = 20 * 1024 * 1024;
const ACCEPT = "image/jpeg,image/png,image/webp,application/pdf";

/** Text, photos and PDFs (FR-CAP-1). Enter sends; Shift+Enter adds a line. "Attach" picks photos or PDFs;
 * "Camera" opens the phone camera. When answering a card in words (FR-REV-4) the card is named above the box. */
export function Composer({ onSend, answering, onCancelAnswer, voiceAvailable }: {
  onSend: (text: string, files: File[]) => Promise<boolean>;
  answering: ReviewCard | null;
  onCancelAnswer: () => void;
  voiceAvailable: boolean;
}) {
  const i18n = useI18n();
  const words = useMessageText();
  const [text, setText] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const camera = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (answering) {
      box.current?.focus();
    }
  }, [answering]);

  function add(list: FileList | null) {
    const chosen = Array.from(list ?? []);
    const next = [...files, ...chosen];
    const tooBig = chosen.find((f) => f.size > MAX_BYTES);
    const wrong = chosen.find((f) => !ACCEPT.split(",").includes(f.type));
    if (next.length > MAX_FILES) {
      setProblem(i18n.t("chat.files.tooMany", { count: MAX_FILES }));
    } else if (tooBig) {
      setProblem(i18n.t("chat.files.tooBig", { name: tooBig.name }));
    } else if (wrong) {
      setProblem(i18n.t("chat.files.wrongType", { name: wrong.name }));
    } else {
      setProblem(null);
      setFiles(next);
    }
    if (picker.current) picker.current.value = "";
    if (camera.current) camera.current.value = "";
  }

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    if ((!text.trim() && files.length === 0) || busy) {
      return;
    }
    setBusy(true);
    const sent = await onSend(text, files);
    setBusy(false);
    if (sent) {
      setText("");
      setFiles([]);
      setProblem(null);
    }
  }

  async function sendVoice(file: File) {
    if (file.size > MAX_BYTES) {
      setProblem(i18n.t("chat.files.tooBig", { name: file.name }));
      return;
    }
    setBusy(true);
    await onSend("", [file]);   // a voice note is its own message: the transcript becomes its text (FR-CAP-2)
    setBusy(false);
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void submit();
    }
  }

  return (
    <form className="composer-wrap" onSubmit={submit}>
      {answering && (
        <div className="answering row between">
          <span>{answering.type === "plan" ? i18n.t("chat.answeringPlan", { title: words.text(answering.body) })
            : i18n.t("chat.answering", { title: words.text(answering.title) })}</span>
          <button type="button" className="link" onClick={onCancelAnswer}>{i18n.t("chat.cancelAnswer")}</button>
        </div>
      )}
      {files.length > 0 && (
        <ul className="chosen-files" aria-label={i18n.t("chat.files.chosen")}>
          {files.map((file, index) => (
            <li key={`${file.name}-${index}`} className="file-chip">
              <span>{file.type === "application/pdf" ? "📄" : "🖼"} {file.name}</span>
              <button type="button" className="link" aria-label={i18n.t("chat.files.remove", { name: file.name })}
                onClick={() => setFiles(files.filter((_, i) => i !== index))}>×</button>
            </li>
          ))}
        </ul>
      )}
      {problem && <p className="error" role="alert">{problem}</p>}
      <VoiceHint available={voiceAvailable} />
      <div className="composer">
        <input ref={picker} type="file" accept={ACCEPT} multiple hidden onChange={(e) => add(e.target.files)} />
        <input ref={camera} type="file" accept="image/*" capture="environment" hidden onChange={(e) => add(e.target.files)} />
        <button type="button" className="icon" aria-label={i18n.t("chat.files.attach")} title={i18n.t("chat.files.attach")}
          onClick={() => picker.current?.click()}>📎</button>
        <button type="button" className="icon" aria-label={i18n.t("chat.files.camera")} title={i18n.t("chat.files.camera")}
          onClick={() => camera.current?.click()}>📷</button>
        <VoiceButton available={voiceAvailable} busy={busy} onAudio={(file) => void sendVoice(file)} />
        <textarea ref={box} rows={1} maxLength={MAX_LENGTH} value={text} placeholder={i18n.t("chat.placeholder")}
          aria-label={i18n.t("chat.placeholder")} onChange={(e) => setText(e.target.value)} onKeyDown={onKeyDown} />
        <button type="submit" className="primary" disabled={busy || (!text.trim() && files.length === 0)}>
          {i18n.t("chat.send")}
        </button>
      </div>
    </form>
  );
}
