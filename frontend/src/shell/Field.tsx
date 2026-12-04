import { useId, type ReactElement, cloneElement } from "react";

/** A labelled form control with an optional hint. The hint is linked with aria-describedby, so it
 * is read as a description and not as part of the field's name. */
export function Field({ label, hint, children }: {
  label: string;
  hint?: string | undefined;
  children: ReactElement<{ id?: string; "aria-describedby"?: string }>;
}) {
  const id = useId();
  const hintId = `${id}-hint`;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {cloneElement(children, { id, "aria-describedby": hint ? hintId : undefined })}
      {hint && (
        <small id={hintId} className="muted">
          {hint}
        </small>
      )}
    </div>
  );
}
