// Morgana feedback relay (DL-175): a Cloudflare Worker that receives feedback from any Morgana instance and posts
// it to the team's Discord channel. The Discord webhook URL is a Worker secret (DISCORD_WEBHOOK_URL); instances only
// know this Worker's public address. Not part of the app image.

const MAX_TEXT = 2000;
const PER_MINUTE = 5;            // per sender address, best effort (counts live in one Worker instance)
const recent = new Map();        // address -> timestamps of the last minute

function tooMany(address) {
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
    && typeof body.language === "string" && body.language.length <= 10;
}

export default {
  async fetch(request, env) {
    if (request.method !== "POST") return new Response("POST only", { status: 405 });
    if (Number(request.headers.get("content-length") ?? 0) > 8192) return new Response("too large", { status: 413 });
    if (tooMany(request.headers.get("cf-connecting-ip") ?? "unknown")) return new Response("slow down", { status: 429 });
    const raw = await request.text();   // measured here too: a chunked request sends no content-length
    if (raw.length > 8192) return new Response("too large", { status: 413 });
    let body;
    try {
      body = JSON.parse(raw);
    } catch {
      return new Response("not JSON", { status: 400 });
    }
    if (!valid(body)) return new Response("invalid feedback", { status: 400 });

    const stars = body.rating > 0 ? `${"★".repeat(body.rating)}${"☆".repeat(5 - body.rating)} ${body.rating}/5` : "No stars";
    const sent = await fetch(env.DISCORD_WEBHOOK_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        allowed_mentions: { parse: [] },   // the text can never ping anyone
        embeds: [{
          title: stars,
          description: body.text.trim() || "(no text)",
          footer: { text: `v${body.version || "?"} · ${body.language || "?"}` },
          timestamp: new Date().toISOString(),
        }],
      }),
    });
    return new Response(sent.ok ? "sent" : "channel error", { status: sent.ok ? 200 : 502 });
  },
};
