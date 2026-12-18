# Team preview

## Local use

Run `python run.py serve --port 8024` with the existing database. Gemini uses the local GEMINI_API_KEY. Analysis requires consent on each form. Only public issue facts, public identifiers, status, scope and the optional question are used. Keep private information out of questions. Generated interpretations need review against the linked sources. Save an analysis before restarting the server or generating 128 more responses. Saved items persist in the shared research database.

With CENSUS_API_KEY present the local server checks for a refresh on startup and daily while running. Successful refreshes are spaced at least seven days apart. Set KOTRA_AUTO_REFRESH=0 to disable. Run `python -m scripts.refresh_intelligence` for an immediate fetch. Avoid simultaneous collectors. A single run targets the month two months before the current month and the latest 30 Federal Register semiconductor search results. It does not backfill missed months. Product pages show checked US export snapshots. The calendar includes semiconductor title matches by publication or effective month outside the alert list. Check each document before determining applicability.

## Staging a shared backend

Use a separate staging host with a private data volume, a reviewed database copy and a dedicated non-admin service account. No public access to the development server or raw data directories. Rotate credentials before staging. The team service uses process environment variables for secrets. Keep the team small and trusted. Analysts share all research items and reports. There is no per-user notebook isolation.

1. Configure an HTTPS hostname and set KOTRA_TEAM_ORIGIN to its exact lowercase origin without a trailing slash. Set KOTRA_ACCESS_FILE to a protected absolute path outside the website.
2. Generate fresh credentials once using `api.operations.make_access_file(policy_path, private_tokens_path)` with two unused paths outside the website. Protect the token file separately. Distribute only the required roles privately. Restart to revoke sessions after rotating tokens.
3. Start `python -m scripts.serve_team` with GEMINI_API_KEY supplied by the service manager. It listens on 127.0.0.1 port 8035. Schedule the refresh command separately with the Census key on that host.
4. The supplied proxy template requires Caddy 2 with request_body support. Validate it on the target with `caddy validate --config scripts/Caddyfile.team --adapter caddyfile`. Configure DNS, firewall, certificate renewal, backups and monitoring. Forward only via the HTTPS proxy. Keep staging restricted to the team network until security review.
5. Verify HTTPS, cookies, login, cross-site request rejection, viewer restrictions, API quotas, report exports and restore from backup. Login and generation limits apply across the whole process.

GitHub Pages remains a static demo. The proxy and Python service require a separate host. Stop the proxy and team service to roll back staging.
