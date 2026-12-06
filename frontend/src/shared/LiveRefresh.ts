import { useEffect, useRef } from "react";
import { useServices } from "../shell/AppServices";

/** NFR-11, FR-DSH-5: reloads a view when a `record_changed` event about one of `recordTypes` arrives (any type when
 * null). Events come in bursts (one per record of an operation), so the reload waits for a short quiet moment. */
export function useLiveRefresh(recordTypes: readonly string[] | null, reload: () => void, delayMs = 300): void {
  const services = useServices();
  const latest = useRef(reload);
  latest.current = reload;
  const types = recordTypes === null ? null : recordTypes.join(",");

  useEffect(() => {
    const wanted = types === null ? null : new Set(types.split(","));
    let timer: number | null = null;
    const off = services.events.on("record_changed", (data) => {
      const type = (data as { record_type?: string } | null)?.record_type ?? "";
      if (wanted !== null && !wanted.has(type)) return;
      if (timer !== null) window.clearTimeout(timer);
      timer = window.setTimeout(() => latest.current(), delayMs);
    });
    return () => {
      off();
      if (timer !== null) window.clearTimeout(timer);
    };
  }, [services, types, delayMs]);
}
