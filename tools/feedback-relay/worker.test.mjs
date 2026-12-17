// The relay's rules (DL-175, DL-176): it posts only to its secret webhook, silences mentions, refuses what is not
// feedback, slows floods, and never echoes the webhook. Node's own test runner: `node --test tools/feedback-relay/`.
import assert from "node:assert/strict";
import { test } from "node:test";
import worker from "./worker.js";

const WEBHOOK = "https://discord.example/api/webhooks/1/secret-token";
const env = { DISCORD_WEBHOOK_URL: WEBHOOK };
const posts = [];
let discordOk = true;
globalThis.fetch = async (url, init) => {
  posts.push({ url, body: JSON.parse(init.body) });
  return { ok: discordOk };
};

let nextAddress = 0;
function send(body, { address = `10.0.0.${++nextAddress}`, method = "POST", raw } = {}) {
  const init = { method, headers: { "content-type": "application/json", "cf-connecting-ip": address } };
  if (method === "POST") init.body = raw ?? JSON.stringify(body);
  return worker.fetch(new Request("https://relay.example/", init), env);
}
const good = { rating: 4, text: "Love it", version: "0.1.0", language: "es" };

test("a valid message goes only to the secret webhook, as an embed", async () => {
  posts.length = 0;
  const response = await send(good);
  assert.equal(response.status, 200);
  assert.equal(posts.length, 1);
  assert.equal(posts[0].url, WEBHOOK);
  const [embed] = posts[0].body.embeds;
  assert.equal(embed.title, "★★★★☆ 4/5");
  assert.equal(embed.description, "Love it");
  assert.equal(embed.footer.text, "v0.1.0 · es");
});

test("mentions in the text never ping anyone", async () => {
  posts.length = 0;
  await send({ ...good, text: "@everyone look" });
  assert.deepEqual(posts[0].body.allowed_mentions, { parse: [] });
});

test("what is not feedback is refused and never posted", async () => {
  posts.length = 0;
  const cases = [
    [{ ...good, rating: 6 }, 400], [{ ...good, rating: -1 }, 400], [{ ...good, rating: 0, text: "  " }, 400],
    [{ ...good, text: "x".repeat(2001) }, 400], [{ ...good, version: 1 }, 400],
  ];
  for (const [body, status] of cases) assert.equal((await send(body)).status, status, JSON.stringify(body).slice(0, 60));
  assert.equal((await send(null, { raw: "not json" })).status, 400);
  assert.equal((await send(null, { raw: JSON.stringify({ ...good, text: "y".repeat(9000) }) })).status, 413);
  assert.equal((await send(null, { method: "GET" })).status, 405);
  assert.equal(posts.length, 0);
});

test("the 6th send in a minute from one address is slowed; others still pass", async () => {
  const statuses = [];
  for (let i = 0; i < 6; i++) statuses.push((await send(good, { address: "10.9.9.9" })).status);
  assert.deepEqual(statuses, [200, 200, 200, 200, 200, 429]);
  assert.equal((await send(good, { address: "10.9.9.8" })).status, 200);
});

test("a Discord failure answers 502", async () => {
  discordOk = false;
  try {
    assert.equal((await send(good)).status, 502);
  } finally {
    discordOk = true;
  }
});

test("no answer ever contains the webhook", async () => {
  const answers = [await send(good), await send({ ...good, rating: 9 }), await send(null, { method: "GET" })];
  for (const answer of answers) assert.ok(!(await answer.text()).includes("secret-token"));
});
