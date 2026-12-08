# Public risk AI gateway

This is the isolated Cloudflare Workers deployment for the existing Python/vanilla UI. It does not host the local API, operational SQLite databases, research writes or a generic Gemini proxy. Wrangler **4.171.1** is development/deployment tooling only; the Python runtime has no new third-party dependency. SQLite-backed Durable Objects provide one global transactional budget across edge locations.

Prepare an artifact under ignored runtime with `python -m scripts.prepare_public_ai --public-data runtime/phase30_20261208/release/public-data.json --output runtime/phase30_20261208/worker`. This copies the reviewed modules, response schema and public evidence. Deploy the generated `wrangler.jsonc`, initially with `AI_ENABLED=false`. Never copy `.env` into the artifact.

Register `GEMINI_API_KEY` and a cryptographically random `SESSION_SECRET` as **Cloudflare Secrets**, then deploy with `AI_ENABLED=true`. Secrets are not configuration `vars`, frontend settings or Git files. Use the official `wrangler secret put` or `secret bulk` stdin interface. Deployment requires user-authorized Cloudflare access. Keep Wrangler credentials in the official credential store.

Configure the existing Pages exporter with `--ai-origin https://kotra-public-risk-ai.dkwl1020-kotra.workers.dev`. Rebuild the Worker evidence whenever public risk input hashes change. A mismatched hash returns409 and never silently analyzes another snapshot. API keys and private questions are not needed in GitHub Actions or another browser/computer.

- Reader sessions expire after15 minutes and bind the allowed origin, reader role and daily HMAC network identity. Origin is a CORS restriction, not proof of user identity. Anonymous users share the bounded service; account-level identity/RBAC is not claimed.
- Default global budget10 generated requests per UTC day, network budget5, concurrent requests2; failed provider requests consume budget. Max20 session requests/network/day and1000 globally. Users on the same network can share a limit.
- Questions max2000 characters, incoming body16KB, evidence48KB, response500KB, provider timeout90 seconds; concurrency leases120 seconds. Only fixed bundled issue/company/product IDs and existing claim/action citations are accepted. No arbitrary URLs, tools, private notes or client-provided evidence are accepted.
- Application request logging is disabled. The budget stores counters, daily HMAC identities and short leases, without raw IPs, questions or answers. Google/Cloudflare service terms and platform-level processing still apply. The code cannot inspect or enforce the Google project's billing tier; do not connect paid billing for free-only operation.
- Gemini503/429, malformed JSON, truncation and unsupported citations fail explicitly without automatic retry, model fallback, fabricated response or a risk-level upgrade.

Tests: `node --test deploy/public-ai/core.test.mjs`; full Python regression includes these contracts. `python scripts/check_public_ai.py --api-origin https://kotra-public-risk-ai.dkwl1020-kotra.workers.dev` performs one real public generation, citation verification and an admin-route denial check. The scoped GitHub workflow runs that test from a separate Linux machine when its workflow file is pushed to the reviewed source branch.

Disable public generation with `AI_ENABLED=false`, or remove the `--ai-origin` setting and rebuild Pages. Keep official read models and saved briefings available. Do not expose or tunnel the local write-capable server.

Phase31 request format: flat claim/action/source enums keep the generation grammar compact. Per-claim source validation still runs on the server and rejects cross-claim citations. Evidence source metadata is deduplicated while retaining publication/update dates, applicability and action type. Only fixed HTTP status codes are returned for diagnostics; raw provider bodies and credentials are never exposed. Provider400/401/403/404 are configuration failures (gateway502), distinct from real provider503 and429. No automatic retries.
