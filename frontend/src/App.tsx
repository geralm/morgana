import { useEffect, useState } from "react";
import { HealthApi } from "./api/HealthApi";

const healthApi = new HealthApi();

/** Phase 1 placeholder: shows that the frontend reaches the backend through the /api proxy. */
export function App() {
  const [backend, setBackend] = useState<string>("checking…");

  useEffect(() => {
    healthApi
      .get()
      .then((health) => setBackend(health.status))
      .catch(() => setBackend("unreachable"));
  }, []);

  return (
    <main style={{ fontFamily: "system-ui, sans-serif", padding: "1.5rem", maxWidth: "40rem" }}>
      <h1>Finance Assistant</h1>
      <p>
        Backend: <strong data-testid="backend-status">{backend}</strong>
      </p>
    </main>
  );
}
