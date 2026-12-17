import { useId, type ReactElement, cloneElement } from "react";

/** What Field gives its control: put these on the control's own element. */
export interface FieldProps {
  id?: string;
  "aria-describedby"?: string | undefined;
  "aria-invalid"?: boolean | undefined;
}

/** A labelled form control with an optional hint and an optional error (DL-154). Both are linked with
 * aria-describedby, so they are read as a description and not as part of the field's name. */
export function Field({ label, hint, error, children }: {
  label: string;
  hint?: string | undefined;
  error?: string | undefined;
  children: ReactElement<FieldProps>;
}) {
  const id = useId();
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  const described = [error ? errorId : null, hint ? hintId : null].filter(Boolean).join(" ") || undefined;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {cloneElement(children, { id, "aria-describedby": described, "aria-invalid": error ? true : undefined })}
      {error && <small id={errorId} className="error field-error">{error}</small>}
      {hint && (
        <small id={hintId} className="muted">
          {hint}
        </small>
      )}
    </div>
  );
}
