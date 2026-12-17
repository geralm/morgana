/** What Enter does in the message box (DL-174). With a mouse and keyboard Enter sends and Shift+Enter breaks the
 * line, as in desktop chat apps. On a touch screen Enter always breaks the line; the send button sends. Enter never
 * sends while an input method is still composing a word. */
export class EnterKeyPolicy {
  private readonly keyboardFirst: boolean;

  constructor(keyboardFirst: boolean) {
    this.keyboardFirst = keyboardFirst;
  }

  /** A device whose main pointer is a mouse or trackpad: it hovers and points finely. */
  static forThisDevice(): EnterKeyPolicy {
    return new EnterKeyPolicy(window.matchMedia("(hover: hover) and (pointer: fine)").matches);
  }

  sends(key: { key: string; shiftKey: boolean; isComposing: boolean }): boolean {
    return this.keyboardFirst && key.key === "Enter" && !key.shiftKey && !key.isComposing;
  }

  /** The label of the on-screen keyboard's Enter key. */
  get hint(): "send" | "enter" {
    return this.keyboardFirst ? "send" : "enter";
  }
}
