# CLAUDE.md — LaunchWitness

Read this file fully at the start of every session. It is the source of truth for how you work in this repo.

## What we are building

LaunchWitness (working name) — GoDaddy Inclusive Innovation Hackathon 2026, Round 2 (build Nov 13–20, 2026).

> Describe your business. LaunchWitness puts it online on GoDaddy, proves a real order reaches you, fixes what breaks, and keeps checking.

A small seller types a few lines + a price list. LaunchWitness builds her site from one fixed template, buys/points her domain, sets up her email, then **proves** it all works (HTTPS, DNS, email records, a real test order arriving in her inbox), repairs or undoes anything that fails during launch, and keeps lightly checking afterwards.

Full product spec: `docs/SPEC.md`. Milestones and acceptance criteria: `docs/BUILD_PLAN.md`.

## Session ritual (every session, no exceptions)

1. **Start:** read `CLAUDE.md`, then `docs/PROGRESS.md` (current milestone, what's done, what's next, open questions). Only read `docs/SPEC.md` / `docs/BUILD_PLAN.md` sections relevant to today's task.
2. **Before coding:** state in 3–6 bullets what you will do this session and which acceptance criteria from `docs/BUILD_PLAN.md` it targets. Wait for the user's OK if the plan changes anything in `docs/SPEC.md`.
3. **While coding:** small commits, each one working. Run tests before every commit.
4. **End:** update `docs/PROGRESS.md` (move items to Done, set Next, add decisions/open questions) and append one entry to `docs/BUILD_LOG.md` (template inside). Then commit.
5. **Save the transcript:** run `bash scripts/save-transcript.sh <N> <milestone>` (e.g. `2 m2`; set `REDACT_EMAILS=<owner's email>` in the shell, never in a file). It copies this session's transcript to `replay/sessions/<date>-s<N>-<milestone>.jsonl`, redacts the owner's personal email (and any webmail address), replaces each secret-looking value with `[REDACTED]` (strict patterns; code like `password: SecretStr` and base64 screenshot data are not flagged), then re-scans. If anything real-looking remains, it saves nothing and exits 1 — **never commit that transcript**; tell the user which lines matched (it prints line numbers and kinds, never values). Commit the saved file only when the script reports a clean scan. `replay/raw/` stays git-ignored.

## Hard rules

- **No secrets anywhere in the repo.** All keys come from environment variables (see `.env.example`). Never print a secret, never write it to a file other than `.env` (which is git-ignored), never paste it into a commit, test, fixture or log. If you see a secret in a file, stop and tell the user.
- **Never spend money.** Do not run any GoDaddy purchase (domain or email) yourself — not via API, not via `gddy`. Purchases are done by the user on godaddy.com with hackathon credit. In code, purchase paths are guarded by `ALLOW_PURCHASE=false` (default) AND a `MAX_SPEND_USD` cap AND an owner approval record. Never change those defaults.
- **GoDaddy environment:** default `GODADDY_ENV=ote` (sandbox). Production calls only when the user sets `GODADDY_ENV=prod` explicitly. Never write DNS to a domain that is not in the app's own database.
- **Claude API budget is $100 total, for the product only.** During development, do not call the live Claude API for UI work: use saved fixtures in `backend/tests/fixtures/`. Live calls only when a task is specifically about the prompt/agent, and keep `max_tokens` tight. Strong model only for the Reader, the S25 page designer (`app/agents/design_site.py`, `CLAUDE_MODEL_STRONG`, `max_tokens` 3000, own cap `DESIGNER_SITE_DAILY_USD`), the mystery shopper's one call (S26, owner-approved: `max_tokens` 600, own cap `MYSTERY_SHOPPER_DAILY_USD`) and the "Ask about your shop" understanding call (S26, owner-approved: `max_tokens` 300, own cap `ASK_DAILY_USD`); cheap model for Namer, Doctor and the other designers (see env vars).
- **The model never acts alone on money or DNS.** Claude only *decides and explains* (Reader, Namer, Doctor). Plain code *acts and checks* (Planner, Executor, Checker). The Doctor may only pick from the fixed playbook in code.
- **Scope:** build the core features in `docs/BUILD_PLAN.md` order. No stretch item until the user says core is done. Out of scope: payments, inventory, WhatsApp/Instagram APIs. **S25 (owner-approved scope change):** Claude may design a shop page's layout and styling as an option next to the template (`SITE_DESIGNER_ENABLED`), but only as allowlisted structural HTML that places code-rendered SLOTS plus allowlisted CSS (`app/sites/site_design.py`, `docs/S25.md`); it never writes the order form, basket, pay/WhatsApp/Call links, the lw-shop marker, Report/Privacy links, prices or her words. Any other generated site code stays out of scope.
- **Don't invent product decisions.** If the spec doesn't answer something, pick the simplest option, write it under "Decisions" in `docs/PROGRESS.md`, and mention it in your end-of-session summary.

## Stack

- Backend: Python 3.12, FastAPI, SQLModel/SQLite, httpx, dnspython, APScheduler, `anthropic` SDK, pytest.
- Frontend: React + Vite + TypeScript, plain CSS (no heavy UI kit).
- Seller sites: server-rendered by FastAPI (Jinja2) from ONE template + the seller's profile, chosen by the `Host` header.
- Infra: one GoDaddy Docker VPS, `docker compose` with `caddy` (HTTPS, on-demand TLS with an `ask` endpoint) + `app` (FastAPI serving API, built frontend and seller sites).
- Email: send via SMTP of the app's one Titan mailbox (`smtpout.secureserver.net`, full address as username, password from env). Read the demo inbox via IMAP (password from env).
- GoDaddy: REST APIs (Domains, DNS, Email) behind one client class, plus `gddy` CLI for manual exploration.

## Repo layout (target)

```
backend/
  app/
    main.py            # FastAPI app, routers, host-based seller site routing
    config.py          # settings from env (pydantic-settings)
    db.py, models.py   # SQLite tables: Business, Plan, DnsBackup, CheckResult, AuditEvent, Approval
    audit.py           # one helper to write AuditEvent rows
    routers/           # health.py (/api/health), internal.py (/internal/tls-ask)
    safety/            # spend_guard.py (ALLOW_PURCHASE + MAX_SPEND_USD + Approval)
    checks/            # dns_resolver.py (public DNS lookups, real + fake)
    agents/            # claude_client.py (fixture|live); reader.py, namer.py, doctor.py (Claude); planner.py, executor.py, checker.py, playbook.py (code)
    integrations.py    # bundle of outside services (fake world or real), FastAPI dependency
    godaddy/           # client.py (ote|prod, scoped DNS writes), availability.py, email.py (mailbox)
    sites/             # templates/seller.html, render.py, hosts.py, routes.py, orders.py
    monitor/           # scheduler.py (light monitoring)
    mail/              # smtp.py, imap.py
  tests/               # pytest; fixtures/ holds saved Claude responses + sample seller inputs
frontend/              # Vite React app
deploy/                # Dockerfile, docker-compose.yml, Caddyfile (local), Caddyfile.prod
docs/                  # SPEC.md, BUILD_PLAN.md, PROGRESS.md, BUILD_LOG.md
scripts/               # build-replay.sh and helpers
```

## Commands (keep this section updated as they become real)

- One-time setup: `cp .env.example .env` · `python3.12 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt` · `cd frontend && npm install`
- Backend tests: `cd backend && ../.venv/bin/pytest -q` (or `pytest -q` with `.venv` activated). Tests block all non-local network calls.
- Backend only (dev): `cd backend && ../.venv/bin/uvicorn app.main:app --reload --port 8000`
- Frontend dev: `cd frontend && npm run dev` (proxies `/api` to :8000) · build: `npm run build` (FastAPI serves `frontend/dist`)
- Run locally (full stack): `docker compose -f deploy/docker-compose.yml up --build` → http://localhost · stop: `docker compose -f deploy/docker-compose.yml down`
- Practice mode: `USE_FAKES=true` (default) runs GoDaddy/DNS/mailbox/HTTP against in-memory fakes; set `SERVER_IP`, `USE_FAKES=false` on the VPS once the real integrations exist (see PROGRESS.md "Real integration TODO").
- Live Claude fixtures (owner's laptop; cloud sessions can't hold the key): `bash scripts/capture_all_live.sh` (17 calls, worst case $0.14, cap must be ≤ $1.50, stops at the first failure; details `docs/LIVE_FIXTURES.md`). Single targets: `cd backend && ../.venv/bin/python ../scripts/capture_live_fixtures.py [--dry-run] reader:<seller> | namer:<seller> | doctor:<check>|all` · spend today: `… --report` · strict check: `REQUIRE_LIVE_FIXTURES=1 pytest -q tests/test_s6_agents.py`. Handwritten test image: `.venv/bin/python scripts/make_handwritten_pricelist.py <out.jpg>`
- Accounts: sign in by email link at `/#/signin` (local: `DEV_MODE=true` shows the link on screen; never on https). The `ADMIN_EMAIL` user is the team: `/#/admin` (approve accounts, pause shops, reports) and the demo fault switch on reports. `ADMIN_TOKEN` (16+ chars) is for command-line tools only (`X-Admin-Token`, no cookies). Every route must be listed in `backend/app/safety/route_table.py` (a test enforces it).
- Live pre-flight (S11c): `cd backend && CLAUDE_MODE=live ../.venv/Scripts/python ../scripts/preflight_live.py [reader|reader:<id>] [namer] [policy] [doctor]` (app routes + live Claude on a scratch DB, cap $0.25/day) · real DNS write-and-undo, **only with the owner's OK each time**: `… ../scripts/preflight_dns_write.py --yes-owner-approved`
- `DNS_MODE=per_shop` (default: one A record per shop) | `wildcard` (owner made `*` by hand; the app reads/writes no shop DNS). `docs/NEXT_SESSION_VPS.md` "If GoDaddy's API refuses us".
- Monitoring: on by default (`MONITOR_ENABLED=true`, starts with the app); tests never start it.
- Save session transcript: `bash scripts/save-transcript.sh <N> <milestone>` · build replay page: `REDACT_EMAILS=<owner email> bash scripts/build-replay.sh` → `replay/build.html` (served at `/build`; redacts emails, secret-scans the page, deletes it on any hit). One Claude Code session = one file in `replay/sessions/` (the replay keeps one copy per session id: if a chat continues, replace its earlier partial file).
- **Production-like stack locally** (HTTPS via Caddy's local CA, `DEV_MODE=false`, fakes, Mailpit at :8025, never reads `.env`): `docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.prod.yml -f deploy/docker-compose.local.yml up -d --build --wait` → https://launchwitness.localhost · checks: `bash scripts/check_m1.sh --local` · details `deploy/README.md`
- E2E (Playwright, 16 flows; S12 flows in `e2e/tests/h-s12.spec.ts`, S13 outbox flows in `e2e/tests/i-s13.spec.ts` (the sign-in one stops/starts the Mailpit container: Docker stack only, skipped otherwise); `LW_CHROME=<path>` uses a pre-installed Chromium): `cd e2e && npm install && npx playwright install chromium && npx playwright test` (Docker stack) or `LW_BASE=http://localhost:8000 LW_MAIL= npx playwright test` (dev server) · `e2e/README.md` · screenshots: `npx playwright test -c screens.config.ts s105` (owner flow → `docs/screenshots/s10-5/`) or `… s105b` (landing → `docs/screenshots/s10-5b/`), `… s12` (S12 report/landing/photos at 375/1440/1917 + a recording → `docs/screenshots/s12/`), `LW_SHOTS=<dir>` to redirect
- **S19B test emails:** monitoring test orders go to the app's own check mailbox, never the seller (`orders.test_audience`). Landing by hand, scripted: `cd e2e && NODE_PATH=$(pwd)/node_modules LW_BASE=<url> node ../scripts/s19b_landing_check.js <shots_dir>`. One check round for a shop from the CLI on the VPS (audited): `lwc exec -T app python - <subdomain> manual|daily < scripts/admin_check_shop.py`
- **S19D live edits:** customers see `live_contact.public_profile` (last confirmed WhatsApp/UPI); New badge `app/sites/newness.py` (`NEW_BADGE_DAYS = 15`); a live shop's changed words go through `businesses.edit_hold` (held -> pending copy, Team page Publish/Discard edit). Hero scroll trace: `cd e2e && NODE_PATH=$(pwd)/node_modules node ../scripts/hero_scroll_trace.js <url> 2` (`LW_CHROME` for full Chrome).
- **S20/S20B payments + signature:** `docs/S20.md`; status links store only sha256 (`orders.new_status_token`); the visible signature strip is `motifs.band_svg` + `.motif-band`. Strip screenshots: `.venv/bin/python scripts/render_theme_shots.py <tmp> && cd e2e && NODE_PATH=$(pwd)/node_modules node ../scripts/shoot_s20b_band.js <tmp> ../docs/screenshots/s20b bakery kitchen gifts`
- Secret scan of the repo + whole git history (values never printed): `bash scripts/secret_scan.sh` · security overview `docs/SECURITY.md`
- **Deploy (S17+):** push `main` to GitHub, then on the VPS `cd ~/LaunchWitness && git pull --ff-only && lwc up -d --build` (read-only deploy key; no more bundles). Brand files: `.venv/Scripts/python scripts/make_brand_assets.py` (from `docs/brand/image.png`); email layout `backend/app/mail/layout.py`.
- **VPS day: `docs/NEXT_SESSION_VPS.md`** (supersedes the order in `docs/RUNBOOK_M1.md`). One app process only (the app refuses a second). DB backup: `bash scripts/backup_db.sh` (7 daily + 4 weekly) · restore: `bash scripts/restore_db.sh <file>`.
- Prod on the VPS: follow `docs/RUNBOOK_M1.md`. Start/update: `docker compose --env-file .env -f deploy/docker-compose.yml -f deploy/docker-compose.prod.yml up -d --build` (Caddyfile.prod, monitoring on, restart always, healthchecks) · M1 check: `bash scripts/check_m1.sh`
- Demo rehearsal (practice, needs the app running, `ADMIN_TOKEN` in env): `python3 scripts/seed_demo.py [--url URL] [--launched]` · reset: `python3 scripts/seed_demo.py --reset`
- Lint: `.venv/Scripts/python -m ruff check backend` (rules pinned in `backend/pyproject.toml`). On Windows use `.venv/Scripts/python -m pytest` (pytest.exe is blocked).
- **Shop themes (S14)**: `backend/app/sites/themes.py` (six themes, accents, rule-based choice, contrast helpers), `templates/seller.html` + `templates/css/` + `templates/art/`, fonts `backend/app/sites/fonts/` (`docs/FONTS.md`, rebuild: `scripts/build_theme_fonts.py`). Screenshots of every theme: `.venv/bin/python scripts/render_theme_shots.py <tmp> && node scripts/shoot_themes.js <tmp> docs/screenshots/s14 && .venv/bin/python scripts/theme_contact_sheet.py docs/screenshots/s14` (owner's look picker: `cd e2e && npx playwright test -c screens.config.ts s14`). Re-capture the theme fields of the Reader fixtures live (laptop only): `cd backend && CLAUDE_MODE=live ../.venv/bin/python ../scripts/capture_live_fixtures.py --theme-only reader:themes` (cap <= $0.10; `--dry-run` first). Claude only picks keys; code draws.
- **Where she sells / payment (S15)**: rules in `backend/app/sites/fulfilment.py`; tests `tests/test_s15_selling.py`; e2e `e2e/tests/k-s15.spec.ts`; screenshots `.venv/bin/python scripts/render_s15_shots.py <tmp> && node scripts/shoot_s15.js <tmp> docs/screenshots/s15`. Reader food marks/allergens are placeholders until `--theme-only` re-capture (STATE).
- **S23 looks + demo photos:** eleven looks in `backend/app/sites/themes.py` (new: patisserie, boutique, glow, wellness, botanical; hero CSS `templates/css/hero_*.css`, per-look touches `templates/css/theme_<key>.css`, `tiles` menu). Demo shops' photos: `backend/app/sites/demo_photos/` (Commons, CC0/BY/BY-SA/PD only, credited on each demo page); rebuild: `.venv/bin/python scripts/make_demo_photos.py [--cache <dir>]` (edit `sources.json`; needs commons/upload/thumb.wikimedia.org). After any look change re-make the strip thumbnails: `cd e2e && node ../scripts/make_demo_thumbs.js [base_url]`. **Design my shop** (S23): `app/agents/designer.py` (keys + headline ideas held to her words; fixtures `designer_<seller>`, live capture `capture_live_fixtures.py designer:<seller>`); Common questions / page order: `app/sites/faq.py`. **S23b "Designed for you by Claude":** spec checks `app/sites/design_spec.py`, the call `app/agents/design_custom.py` (fixtures `designer_custom_<seller>`, capture `capture_live_fixtures.py designer_custom:<seller>`), card `frontend/src/CustomDesign.tsx`; e2e `e2e/tests/v-s23b.spec.ts` (`LW_SHOTS=<dir>`). **S23b mystery shopper:** `app/agents/mystery.py`, `docs/CHECKS_MATRIX.md` section 6.
- **S25 "Design a whole new page for me"** (behind `SITE_DESIGNER_ENABLED`, default false; rules `docs/S25.md`, checks `docs/CHECKS_MATRIX.md` section 8): sanitizer `app/sites/site_design.py`, page + checks `app/sites/site_check.py`, call `app/agents/design_site.py` (fixtures `fixtures/claude/designer_site_<seller>`, live capture `capture_live_fixtures.py designer_site:<seller>`; re-check replies already paid for, no call, prints every problem one per line: `… --recheck designer_site:<seller>`); allowed CSS = `site_design.PROPS` (the prompt's list is written from it), routes `POST/PUT /api/businesses/{id}/design/site`, preview `?look=site`. Tests `tests/test_s25_*.py`; e2e (dev server started with `SITE_DESIGNER_ENABLED=true`, skips otherwise): `cd e2e && LW_BASE=http://localhost:8000 LW_MAIL= npx playwright test w-s25` (`LW_SHOTS=../docs/screenshots/s25`).
- **S24 buy / book / join:** per-item `sold_as` ("" item, "service", "class"), page words, batches, video links: `backend/app/sites/offering.py`; Describe asks what customers do (`offers`, `timings`, `videos` form fields), `offering.settle` applies it; bookings are orders (`fulfilment` "" or "visit"); demo gallery `#/demos` (`/demo`, `/demos` redirect). Tests `tests/test_s24_offerings.py`, e2e `e2e/tests/u-s24.spec.ts` (`LW_SHOTS=<dir>` saves the screenshots, e.g. `docs/screenshots/s24`).
- Seller site gallery (6 very different sellers, phone + laptop screenshots): `.venv/bin/python scripts/render_site_gallery.py <tmp_dir> && node scripts/shoot_site_gallery.js <tmp_dir> docs/screenshots/<session>` (warns on sideways scrolling)
- App pages: `/` landing + contact form + "Check any address" (`#check`) · `/#/new` describe (signed in) · `/#/try` describe (guest practice) · `/#/signin[?next=]` · `/#/shops` · `/#/b/<id>` review · `/#/b/<id>/launch` name · `/#/b/<id>/plan/<pid>` approve · `/#/b/<id>/report` · `/#/b/<id>/orders` · `/#/account` · `/#/admin` team · `/#/got-it?token=` ("Yes, I got it") · `/r/<token>` shared report · `/demo/meera|imran|sunita` demo shops · `/build` replay
- **S27 "Ask about your shop" (Q&A assistant)**: `ASK_ASSISTANT_ENABLED` (default true; false = S26 Fix 3 exactly, which `ASK_ENABLED=false` falls back further from). `app/agents/help_sheet.py` (how the app works, in plain sentences, each with its source; a test checks every `#/` page it names is a real route) + the S27 half of `app/agents/ask.py` (two strong-model calls, `max_tokens` 500, shared cap `ASK_DAILY_USD=1.00`, fixtures `ask_reply_<seller>` / `ask_final_<seller>` — the `ask_` prefix is what the cap query counts). Thread in `AskTurn` (owner-only, never in the audit log, purged after 7 days), `ASK_PER_DAY=30`. Live eval (laptop, owner's call): `cd backend && ../.venv/Scripts/python ../scripts/ask_eval.py --dry-run` (prompts + worst case ≈ $0.33, no key) then `CLAUDE_MODE=live … ask_eval.py`. Tests `tests/test_s27_ask.py`, e2e `e2e/tests/x-s27.spec.ts`, rules `docs/CHECKS_MATRIX.md` §6.
- S12: product photos `app/photos.py` (Pillow, WebP ×2, stored in SQLite, `/photos/<name>-<w>.webp`); incident timeline `app/incidents.py`; "Describe the problem" `POST /api/businesses/{id}/describe-problem`; staged faults `a_record|marker|cert|smtp_login` on the report's demo switch; S12 Doctor fixtures: `… capture_doctor_investigation.py --s12` (cap $0.10).
- Go-live checklist (S10.5): `app/golive.py`; only real launches are gated. Tests use `tests/conftest.py::ready_for_real`, e2e `helpers.readyForReal`.
- Proof chain: every report claim comes from `Evidence` rows (`app/proof.py`); the checker reaches shops only through `shop_web` (in-process for practice, `SafeWeb` SSRF guard otherwise). Evidence is a per-shop hash chain, append-only (`app/chain.py`; write only through `proof.add`; public check `GET /r/<token>/verify`). Handoff for the next session: `docs/STATE_FOR_NEXT_SESSION.md`.

## Style

- Small, readable modules; type hints; no clever abstractions.
- Every external call (GoDaddy, Claude, SMTP, IMAP, DNS) goes through one wrapper that can be faked in tests.
- Every action that changes state writes an `AuditEvent` (who/what/when/result).
- User-facing text is plain English a non-technical shop owner understands. No "MX", "A record" etc. in the seller UI — technical detail goes in an expandable "details" area.
- Commit messages: imperative, short, prefixed by milestone, e.g. `M2: add DNS backup before writes`.
