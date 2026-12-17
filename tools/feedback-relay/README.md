# Feedback relay

Morgana instances send feedback (stars, text, app version, language) here; this Worker posts it to your Discord
channel. The Discord webhook stays a secret of the Worker and never ships in the app (DL-175). When the owner ticks
"Include anonymous usage details", the counts listed in [docs/DIAGNOSTICS.md](../../docs/DIAGNOSTICS.md) come too and
are attached as `diagnostics.json` (DL-178). Deploy again after changing `worker.js`.

```
instance backend ──POST JSON──► this Worker ──embed (+ diagnostics.json)──► Discord #feedback
```

## Deploy (once)

1. In Discord: channel settings › Integrations › Webhooks › New Webhook › copy its URL.
2. From this folder, with a free Cloudflare account:

   ```sh
   npx wrangler login
   npx wrangler deploy                          # prints https://morgana-feedback-relay.<you>.workers.dev
   npx wrangler secret put DISCORD_WEBHOOK_URL  # paste the webhook URL when asked
   ```

3. On each instance, in a `.env` file beside `docker-compose.yml` (not committed):

   ```sh
   APP_FEEDBACK_URL=https://morgana-feedback-relay.<you>.workers.dev
   ```

   then `docker compose up -d`. Settings › Support and feedback turns on.

## Check it

| Check | Command | When |
|---|---|---|
| The relay's rules | `node --test worker.test.mjs` (from this folder; CI runs it on every push) | after changing `worker.js` |
| The live chain | `./smoke-test.sh` (reads `APP_FEEDBACK_URL` from the repository's `.env`, or pass the URL) | after `wrangler deploy`, after replacing the webhook, after the relay's address changes |
| The secret is set | `npx wrangler secret list` (shows the name, never the value) | any time |

The smoke test posts one real message to the channel. `502` means the webhook secret is wrong or deleted: create a new
webhook in Discord and run `npx wrangler secret put DISCORD_WEBHOOK_URL` again.
