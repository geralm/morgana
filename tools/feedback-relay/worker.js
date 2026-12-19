// Morgana feedback relay (DL-175): a Cloudflare Worker that receives feedback from any Morgana instance and posts
// it to the team's Discord channel. The Discord webhook URL is a Worker secret (DISCORD_WEBHOOK_URL); instances only
// know this Worker's public address. Not part of the app image. Anonymous usage details (DL-178, docs/DIAGNOSTICS.md),
// sent only when the owner ticks the box, arrive as `diagnostics` and are attached as diagnostics.json.

const MAX_TEXT = 2000;
const MAX_BODY = 65_536;
const MAX_DIAGNOSTICS = 49_152;
const DIAGNOSTICS_SCHEMAS = { 1: ["schema", "days", "app", "providers", "turns", "ratings", "documents", "review"] };
const PER_MINUTE = 5;            // per sender address
const recent = new Map();        // address -> timestamps of the last minute, where no limiter is bound

// The address is public: it ships inside every desktop app (DL-184), so the limit is kept by Cloudflare's rate
// limiter (FEEDBACK_LIMITER in wrangler.toml), shared by every Worker instance. Without that binding (local runs,
// the tests) the count lives in this instance.
async function tooMany(address, env) {
  if (env.FEEDBACK_LIMITER) return !(await env.FEEDBACK_LIMITER.limit({ key: address })).success;
  const now = Date.now();
  const times = (recent.get(address) ?? []).filter((t) => now - t < 60_000);
  times.push(now);
  recent.set(address, times);
  return times.length > PER_MINUTE;
}

function valid(body) {
  return body && Number.isInteger(body.rating) && body.rating >= 0 && body.rating <= 5
    && typeof body.text === "string" && body.text.length <= MAX_TEXT
    && (body.rating > 0 || body.text.trim().length > 0)
    && typeof body.version === "string" && body.version.length <= 20
    && typeof body.language === "string" && body.language.length <= 10
    && (body.diagnostics === undefined || validDiagnostics(body.diagnostics));
}

/** A schema this relay knows, with only that schema's top-level fields, and small. */
function validDiagnostics(d) {
  if (!d || typeof d !== "object" || Array.isArray(d)) return false;
  const known = DIAGNOSTICS_SCHEMAS[d.schema];
  return Boolean(known) && Object.keys(d).every((k) => known.includes(k))
    && JSON.stringify(d).length <= MAX_DIAGNOSTICS;
}

export default {
  async fetch(request, env) {
    if (request.method !== "POST") return new Response("POST only", { status: 405 });
    if (Number(request.headers.get("content-length") ?? 0) > MAX_BODY) return new Response("too large", { status: 413 });
    if (await tooMany(request.headers.get("cf-connecting-ip") ?? "unknown", env)) return new Response("slow down", { status: 429 });
    const raw = await request.text();   // measured here too: a chunked request sends no content-length
    if (raw.length > MAX_BODY) return new Response("too large", { status: 413 });
    let body;
    try {
      body = JSON.parse(raw);
    } catch {
      return new Response("not JSON", { status: 400 });
    }
    if (!valid(body)) return new Response("invalid feedback", { status: 400 });

    const stars = body.rating > 0 ? `${"★".repeat(body.rating)}${"☆".repeat(5 - body.rating)} ${body.rating}/5` : "No stars";
    const message = {
      allowed_mentions: { parse: [] },   // the text can never ping anyone
      embeds: [{
        title: stars,
        description: body.text.trim() || "(no text)",
        footer: { text: `v${body.version || "?"} · ${body.language || "?"}${body.diagnostics ? " · + diagnostics" : ""}` },
        timestamp: new Date().toISOString(),
      }],
    };
    let init = { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(message) };
    if (body.diagnostics) {   // Discord takes a file as multipart: the message in payload_json, the file beside it
      const form = new FormData();
      form.append("payload_json", JSON.stringify(message));
      form.append("files[0]", new Blob([JSON.stringify(body.diagnostics, null, 2)], { type: "application/json" }),
        "diagnostics.json");
      init = { method: "POST", body: form };
    }
    const sent = await fetch(env.DISCORD_WEBHOOK_URL, init);
    return new Response(sent.ok ? "sent" : "channel error", { status: sent.ok ? 200 : 502 });
  },
};
