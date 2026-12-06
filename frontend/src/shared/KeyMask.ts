/** DL-147: how a key is shown, the same rule the server uses for a saved key: the first 3 and last 5 characters;
 * a key shorter than 16 is fully hidden. Used for "Will be saved as …" while the owner types a new key. */
export class KeyMask {
  static readonly MIN_LENGTH = 16;

  mask(key: string): string {
    const k = key.trim();
    return k.length >= KeyMask.MIN_LENGTH ? `${k.slice(0, 3)}…${k.slice(-5)}` : "••••";
  }
}
