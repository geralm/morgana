#!/bin/sh
# Smoke test of the live feedback chain (DL-176): this relay → your Discord channel.
# Run after `wrangler deploy`, after `wrangler secret put DISCORD_WEBHOOK_URL`, or when the relay's address changes.
# It posts ONE real message to the channel. It never sees the webhook: only Cloudflare holds it.
# Usage: tools/feedback-relay/smoke-test.sh [relay URL]   (default: APP_FEEDBACK_URL from the repository's .env)
set -u
here=$(cd "$(dirname "$0")" && pwd)
url=${1:-}
if [ -z "$url" ] && [ -f "$here/../../.env" ]; then
  url=$(sed -n 's/^APP_FEEDBACK_URL=//p' "$here/../../.env" | tail -1 | tr -d '"'"'"' \r')
fi
[ -n "$url" ] || { echo "No relay URL: pass it, or set APP_FEEDBACK_URL in .env"; exit 2; }

failed=0
when=$(date -u +%Y-%m-%dT%H:%M:%SZ)
diagnostics='{"schema":1,"days":30,"turns":{"total":0}}'   # DL-178: arrives as diagnostics.json beside the message
body=$(printf '{"rating":5,"text":"Smoke test from %s at %s","version":"smoke","language":"en","diagnostics":%s}' \
  "$(hostname)" "$when" "$diagnostics")
answer=$(curl -s -m 15 -w ' %{http_code}' -X POST "$url" -H 'content-type: application/json' -d "$body")
if [ "$answer" = "sent 200" ]; then echo "PASS  a message reached Discord (look for: $when, with diagnostics.json attached)"
else echo "FAIL  sending: got '$answer', expected 'sent 200' (502 = the webhook secret is wrong or deleted)"; failed=1; fi

answer=$(curl -s -m 15 -o /dev/null -w '%{http_code}' -X POST "$url" -H 'content-type: application/json' \
  -d '{"rating":9,"text":"","version":"smoke","language":"en"}')
if [ "$answer" = "400" ]; then echo "PASS  the guard refuses what is not feedback"
else echo "FAIL  guard: got $answer, expected 400"; failed=1; fi

answer=$(curl -s -m 15 -o /dev/null -w '%{http_code}' -X POST "$url" -H 'content-type: application/json' \
  -d '{"rating":5,"text":"","version":"smoke","language":"en","diagnostics":{"schema":1,"messages":["x"]}}')
if [ "$answer" = "400" ]; then echo "PASS  the guard refuses usage details with unknown fields"
else echo "FAIL  usage-details guard: got $answer, expected 400 (deploy the relay again?)"; failed=1; fi
exit $failed
