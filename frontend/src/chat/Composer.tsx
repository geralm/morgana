import { useEffect, useLayoutEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useI18n } from "../shared/i18n/I18n";
import { useMessageText } from "../shared/i18n/MessageText";
import { Icon } from "../shared/Icon";
import type { Mode, ReviewCard } from "../types/api";
import { ModeMenu } from "./ModeMenu";
import { EnterKeyPolicy } from "./EnterKeyPolicy";
import { VoiceButton, VoiceHint } from "./VoiceButton";

const MAX_LENGTH = 4000;
// DL-57: what a message may carry. The server checks again, from the file's bytes.
const MAX_FILES = 10;
const MAX_BYTES = 20 * 1024 * 1024;
const ACCEPT = "image/jpeg,image/png,image/webp,application/pdf";
const MAX_LINES = 4;   // DL-174: the box grows with its text up to 4 lines, then scrolls

/** Text, photos and PDFs (FR-CAP-1). Enter sends with a keyboard and breaks the line on a touch screen
 * (EnterKeyPolicy, DL-174). "Attach" picks photos or PDFs; "Camera" opens the phone camera. When answering a card in words (FR-REV-4) the card is named above the box. */
export function Composer({ onSend, answering, onCancelAnswer, voiceAvailable, mode, modeBusy, onModeChange }: {
  onSend: (text: string, files: File[]) => Promise<boolean>;
  answering: ReviewCard | null;
  onCancelAnswer: () => void;
  voiceAvailable: boolean;
  mode: Mode;
  modeBusy: boolean;
  onModeChange: (mode: Mode) => void;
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
  const enter = useMemo(() => EnterKeyPolicy.forThisDevice(), []);

  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const style = getComputedStyle(el);
    const frame = parseFloat(style.paddingTop) + parseFloat(style.paddingBottom)
      + parseFloat(style.borderTopWidth) + parseFloat(style.borderBottomWidth);
    const tallest = parseFloat(style.lineHeight) * MAX_LINES + frame;
    el.style.height = "auto";
    const wanted = el.scrollHeight + parseFloat(style.borderTopWidth) + parseFloat(style.borderBottomWidth);
    el.style.height = `${Math.min(wanted, tallest)}px`;
    el.style.overflowY = wanted > tallest ? "auto" : "hidden";
  }, [text]);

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
    if (enter.sends({ key: event.key, shiftKey: event.shiftKey, isComposing: event.nativeEvent.isComposing })) {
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
              <Icon name={file.type === "application/pdf" ? "file" : "image"} size={16} /><span>{file.name}</span>
              <button type="button" className="link" aria-label={i18n.t("chat.files.remove", { name: file.name })}
                onClick={() => setFiles(files.filter((_, i) => i !== index))}><Icon name="close" size={16} /></button>
            </li>
          ))}
        </ul>
      )}
      {problem && <p className="error" role="alert">{problem}</p>}
      <VoiceHint available={voiceAvailable} />
      <div className="composer">
        <textarea ref={box} rows={1} maxLength={MAX_LENGTH} value={text} placeholder={i18n.t("chat.placeholder")}
          aria-label={i18n.t("chat.placeholder")} enterKeyHint={enter.hint}
          onChange={(e) => setText(e.target.value)} onKeyDown={onKeyDown} />
        <div className="composer-tools">
          <input ref={picker} type="file" accept={ACCEPT} multiple hidden onChange={(e) => add(e.target.files)} />
          <input ref={camera} type="file" accept="image/*" capture="environment" hidden onChange={(e) => add(e.target.files)} />
          <button type="button" className="icon" aria-label={i18n.t("chat.files.attach")} title={i18n.t("chat.files.attach")}
            onClick={() => picker.current?.click()}><Icon name="paperclip" /></button>
          <button type="button" className="icon" aria-label={i18n.t("chat.files.camera")} title={i18n.t("chat.files.camera")}
            onClick={() => camera.current?.click()}><Icon name="camera" /></button>
          <VoiceButton available={voiceAvailable} busy={busy} onAudio={(file) => void sendVoice(file)} />
          <ModeMenu mode={mode} disabled={modeBusy} onChange={onModeChange} />
          <button type="submit" className="send" aria-label={i18n.t("chat.send")} title={i18n.t("chat.send")}
            disabled={busy || (!text.trim() && files.length === 0)}>
            <Icon name="arrow-up" size={20} />
          </button>
        </div>
      </div>
    </form>
  );
}
