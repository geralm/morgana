# Feedback relay

Morgana instances send feedback (stars, text, app version, language) here; this Worker posts it to your Discord
channel. The Discord webhook stays a secret of the Worker and never ships in the app (DL-175).

```
instance backend ──POST JSON──► this Worker ──embed──► Discord #feedback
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

## Try it

```sh
curl -X POST https://morgana-feedback-relay.<you>.workers.dev \
  -H 'content-type: application/json' -d '{"rating":5,"text":"hello","version":"0.1.0","language":"en"}'
```
