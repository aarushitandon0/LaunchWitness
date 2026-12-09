# Build log — how LaunchWitness was built with Claude Code

One entry per Claude Code session, newest last. This is what judges read to understand the process; the full transcripts are in the combined replay at `/build`.

## Template (copy for each session)

```
### Session N — YYYY-MM-DD — <short title>
- Goal: <milestone + acceptance criteria targeted>
- Asked Claude to: <1–2 lines>
- Claude built: <files/features>
- I changed / rejected: <what the human decided or corrected>
- Result: <ACs passed, tests, what works now>
- Next: <one line>
```

---

### Session 0 — 2026-11-14 — Ideation and spec
- Goal: settle the idea and plan before writing code.
- Worked with Claude (chat) to pressure-test the idea: dropped "rollback after launch" as the hero after realizing that in a setup we control, little breaks post-launch; moved repair into the launch itself; kept light monitoring.
- Output: `docs/SPEC.md`, `docs/BUILD_PLAN.md`, `CLAUDE.md`.
- Next: M0 scaffold.

### Session 1 — 2026-11-14 — M0 scaffold (local, no external calls)
- Goal: M0, all three ACs (compose serves page + health ok; pytest incl. purchase-blocked and tls-ask tests; no real network in tests, no secrets).
- Asked Claude to: read the docs, propose a file-by-file plan mapped to ACs, then build M0 with every external service behind a wrapper with a fake.
- Claude built: FastAPI backend (`config`, `db`, six SQLModel tables, `audit` helper, `/api/health`, `/internal/tls-ask`); wrappers + fakes for GoDaddy (ote|prod), Claude (fixture|live), SMTP, IMAP, DNS; spend guard; 3 Indian seller fixtures (home cakes, tiffin, tailor) + a placeholder Reader fixture; Vite/React/TS health page; Dockerfile, compose, local + prod Caddyfiles; an autouse pytest guard that blocks and records any non-local network call.
- I changed / rejected: approved the plan as proposed. Notable fixes during the session: the network guard first let traffic escape via the sandbox's local HTTPS proxy (fixed by clearing proxy env vars in tests); dnspython swallows the guard's error, so that test asserts on the guard's record instead; one commit had gone in with a failing test hidden by a pipe and was amended before pushing.
- Result: 52 tests pass; stack verified at http://localhost through Caddy (health ok, `/internal/*` blocked); both Caddyfiles validate. In the cloud sandbox the image needed a scratch-only CA build secret; repo Dockerfile unchanged.
- Next: M1 — buy VPS/app domain/mailbox (user), deploy prod mode, real HTTPS.

### Session 2 — 2026-11-14 — M2 Reader + seller site, then M3 launch engine and M4 repair code (all on fakes)
- Goal: M2 (all 4 ACs), then — after the user postponed live calls — M3 against fakes (backup-before-write, domain-in-DB, purchase-blocked ACs) and the code-only parts of M4 (playbook, Doctor refuse-outside-playbook, Checker).
- Asked Claude to: follow the ritual, add a transcript-saving step, build the Reader/review/site/orders in fixture mode and ask before any live call; later, build M3 entirely against fakes and list every real-integration gap for the next session.
- Claude built: `scripts/save-transcript.sh` (redact + secret-scan, never saves on a match) and a replay script that also reads `replay/sessions/`; live Claude spend cap + max_tokens + usage table; Reader (strict Pydantic profile, one retry, photo input); review screen; ONE mobile-first seller template (menu by category in ₹, WhatsApp link, server-side UPI QR, privacy page) served by Host header; order form → DB + email. Then: fake world (scoped DNS writes, availability, mailbox, authoritative DNS, HTTP probe), Namer, Planner (steps + before/after diff + cost), approval card, Executor with guards and resumable step log, mailbox create/adopt/poll/retry; Checker (8 checks), 5-fix playbook, Doctor with max 3 attempts.
- I changed / rejected: approved the plan; postponed M1 (credit not confirmed); declined live Claude calls for now (no API key) — fixtures stay placeholders. Claude caught that its first secret-scan printed part of the matched secret and changed it to print line numbers only; it also replaced whole-zone DNS replace with per-record writes so a launch can't wipe unrelated records.
- Result: 183 tests pass (1 skipped: live HTTPS needs the VPS). M2 done; M3 done except the real-infra AC; M4 code-only parts done. Verified in a real browser at phone width: describe → review → edit price → site → order; free-address launch → approve → done; own-name launch → stops at purchase with a plain message. Live Claude spend: $0.
- Next: M1 purchases + VPS, then plug in the "Real integration TODO" list in PROGRESS.md and record live fixtures.
- Follow-up (same session): the transcript secret scan matched 6 false positives (code annotations, the scanner's own fake test key, random bytes in a screenshot) and refused to save. On the user's instruction Claude rewrote the scan as `scripts/transcript_scrub.py`: redact matched values with `[REDACTED]` and keep the rest, skip code annotations and base64 images, refuse to save if an independent re-scan still finds anything (15 tests). The session 2 transcript was then saved and committed.

### Session 3 — 2026-11-14 — M4 rest: launch report, demo fault, monitoring, owner links (all on fakes)
- Goal: finish M4 against fakes: AC1 (green sandbox run with times), AC2 (demo fault → Doctor → fix → green, audited), AC4 ("Run checks now" + scheduled jobs); plus the guards needed before judges get a public link.
- Asked Claude to: record my answers to two open questions (email plan shown as a separate estimate; owner link with a hashed token instead of accounts), build the report page, an admin-only demo fault, APScheduler light monitoring, per-visitor limits and a practice-only public path, then check the whole flow in a real browser at phone width.
- Claude built: `safety/access.py` (owner key, admin token, visitor id, limits); per-business integrations (practice businesses always use the fake world); `agents/launch_check.py` (CheckRun, demo fault, Doctor repairs, days left); `monitor/scheduler.py` (15-min + daily jobs, 1-minute re-check, alerts once per problem, expiry warnings); `routers/report.py`; new `settings_match` check; certificate/domain end dates on the wrappers; frontend owner-link page, report page, team sign-in + demo switch, "Pretend I bought it (practice)", email-plan line, personal email field.
- I changed / rejected: Claude found that DMARC only exists on own-name launches, which can't finish in practice without a purchase; I chose a practice-only "Pretend I bought it" button over moving the demo fault to the site address. I confirmed the practice-only reading of the live-link guard and asked for the visitor limit on "describe" too. $24/year is a placeholder email price to check against the cart.
- Result: 245 tests pass, 2 skipped (real-infra). Browser run at iPhone width passed end to end. It caught three things that were then fixed: passing checks said the same thing twice; a confusing "I bought it, resume" button in practice; and in practice "Open my website" pointed at the pretend own-name domain (which could be someone's real site). Live Claude spend $0, GoDaddy spend $0.
- Next: M1 purchases + VPS, Fable session for the real-integration TODO list (now 16 rows), then M4 AC5 evening launch and M5.

### Session 4 — 2026-11-14 — M1 + M5 prep without real infrastructure
- Goal: do every M1 and M5 task that doesn't need the VPS, GoDaddy credit or a Claude key, so the next session is just following steps.
- Asked Claude to: build the landing page + contact form, `/build`, deploy prep (Dockerfile without the sandbox workaround, prod compose, DB backup), a copy-paste M1 runbook with checks, an M1 check script, a demo seeder, and README + project brief drafts; then secret-scan and publish the build replay.
- Claude built: landing page (`/`) with contact form → Mailer → app mailbox; `/build` route; `deploy/docker-compose.prod.yml`; `scripts/backup_db.sh` (+ restore), `scripts/check_m1.sh`, `scripts/seed_demo.py` (+ admin-only practice reset endpoint); `docs/RUNBOOK_M1.md`, `README.md`, `docs/PROJECT_BRIEF.md`; build-replay now redacts my email and scans the published page (`transcript_scrub.py --check`).
- I changed / rejected: asked for the secret scan + email redaction on `build.html` before committing it, and approved replacing the partial session 3 transcript with one complete file for this chat (sessions 3 + 4 share one Claude Code session).
- What testing caught: the Docker build here fails only on the sandbox proxy certificate (a scratch copy with the CA as a build secret built and ran healthy — still to confirm with a plain build on the VPS); the first DB restore crash-looped the app because `docker cp` left the file owned by root, so restore became `--restore` that fixes ownership; the replay scan refused to publish because the Session 1 copy still held the sandbox's public default Java truststore password, so that copy was re-scrubbed.
- Result: 258 tests pass, 2 skipped (real infra). Prod stack verified locally (healthy, HTTPS, `/internal` blocked, monitoring on); backup/prune/restore, seeder and reset tested; landing page checked at iPhone width. `$0` spend.
- Next: on the VPS, `docs/RUNBOOK_M1.md` top to bottom, then the integration rows in its step 11 order.

### Session 5 — 2026-11-14 — Design and motion pass
- Goal: make the demo feel premium and smooth (M5 demo polish), at iPhone width and on a laptop. No changes to the spec or to any backend behaviour.
- Asked Claude to: build design tokens, animate the app flow (step transitions, streaming launch log, checks going green one by one, red → Doctor sentence → green), and build a scroll-linked landing page inspired by (not copied from) a reference video: cream hero card inside a dark frame with a notch nav, dark sections sliding over it, cards that expand in lime, a slow marquee. Seller template only lightly polished. Respect reduced motion.
- Claude built: `tokens.css`, `motion.tsx` (drawn tick, typing text, reduced-motion hook), a rewritten `styles.css`, the dark-frame app shell with page transitions, the new landing (code-drawn layered shape, sticky hero, 4 expanding step cards, GoDaddy marquee, promises, contact), the streaming launch log with progress bar, and the report playback. Added framer-motion.
- I changed / rejected: picked Inter Tight; asked that it fit laptops too (landing is two-column on wide screens, step cards sit in a row and expand sideways).
- Result: walked the full practice flow in Chromium at 390 px and 1440 px, including the demo DMARC fault being explained and fixed on screen. Frame-time test found the hero jank came from fading the whole hero's opacity; replaced it with one overlay (0 slow frames on the phone test). On mobile the shape first covered the headline; moved it above. 258 tests pass.
- Next: M1 on the real VPS (runbook).

### Session 6 — 2026-11-14 — Real Claude agents (prepared; live calls moved to the laptop)
- Goal: replace every placeholder Claude fixture with a live one, stress the Reader with hard inputs (messy WhatsApp, Hinglish, no categories, handwritten photo, prompt injection), quality-gate the Namer and Doctor, make the public path fall back to fixtures when the cap is hit, and quote a cost per launch. Budget: at most $1.50 of live Claude.
- Asked Claude to: plan first, spend as little as possible, stop calling Claude the moment something fails and fix it offline, add a prompt-injection input and test, then push, merge, rebuild the replay and run the app locally for me.
- Claude built: a capture script for all three agents (one call per target, no retry, stops at the first failure, raw replies kept for offline debugging, `--dry-run` cost estimate, `--report` spend) + a one-command laptop wrapper that refuses a cap above $1.50; five hard Reader inputs incl. a generated handwritten-style photo and an injection attempt; `tests/test_s6_agents.py` quality gates; `FallbackClaudeClient` + friendly UI notes; prompt changes (Reader treats input as data; Namer .in + .com; Doctor sees only the fixes allowed for that check).
- I changed / rejected: lowered the budget from $3 to $1.50; added the prompt-injection case; when the cloud session turned out unable to hold an Anthropic key, I chose to run the 17 live calls on my laptop and asked for everything else to be finished and merged.
- What checking caught: Haiku 5.5 thinks by default, so a 200-token Doctor reply could have been cut off and wasted a call (thinking now off). The first `.in`/`.com` rule rewrote the names list and broke the ranking tests (moved into `rank`). The fallback tests first changed the wrong app object (now use the test client's app). The injection test was checked to fail on a deliberately "hacked" reply.
- Result: 292 tests pass, 13 skip (11 wait for the live fixtures). Worst case for all 17 live calls: $0.14. Estimated ≈ 1 cent per launch. **Live Claude spend this session: $0.00** (ClaudeUsage table empty).
- Next: run `bash scripts/capture_all_live.sh` on the laptop, commit the fixtures, fill in the measured cost per launch; then M1 on the VPS.

### Session 7 — 2026-11-14 (UTC) — Live Claude fixtures
- Goal: replace the placeholder Reader/Namer/Doctor fixtures with real replies, pass the session 6 quality gates in strict mode, and measure the cost per launch. Budget: at most $1.50, as little as possible.
- Asked Claude to: follow the ritual, never read or print `.env`, dry-run first and wait for my "go", make one live call per target with no retries, stop and fix offline on any failure, then commit the fixtures + docs, save the transcript, rebuild the replay and merge.
- Claude built: Windows support in `scripts/capture_all_live.sh` (`.venv/Scripts`, `python -m pytest`), a Windows note in `docs/LIVE_FIXTURES.md`, the 17 live fixtures, and test updates for the new fixture text; measured cost table in PROGRESS.md.
- What checking caught: before any call, the Anthropic SDK wouldn't import because Windows Application Control blocks `jiter` 0.19.0's DLL; an older `jiter` (0.11.1) loads and is allowed by the SDK, so it was installed in the local venv only. After the calls, the script's last step failed because `pytest.exe` is blocked too (switched to `python -m pytest`; no extra spend). The full suite then showed 6 older tests pinned to the placeholder text (e.g. "Meera's Home Cakes"); one landing test was passing only because the old host name no longer existed, so it was updated too.
- Result: all 17 calls succeeded first time: prompt injection ignored, all 6 handwritten prices right, Namer gives 5 × (.in, .com), Doctor sentences jargon-free. Strict gates 43/43; full suite 303 passed, 2 skipped. **Live Claude spend: $0.0726** (ClaudeUsage, 17 rows). **Measured ≈ $0.010 per launch (about 1 cent).**
- Next: M1 on the VPS (`docs/RUNBOOK_M1.md`).

### Session 8 — 2026-11-14 — Shop redesign: one generic template for every seller
- Goal: M5 demo polish. The seller site looked like a plain text page on a laptop, listed the menu twice, treated delivery as a product and had nowhere to put "order 2 days ahead".
- Asked Claude to: first think through what a small seller actually needs (orders, payment, tracking, being told about orders) and list the holes, then redesign the template, keeping it generic: badges only from data, `allow_item_message` as a profile field (default off), fixed category palette, tested on 6 very different sellers at 375 and 1440 px, a scope guard for booking businesses, UPI display name + FSSAI number, never a "Verified" label. Then fold everything about payments and tracking into a session 9 prompt and update SPEC.
- Claude built: the new `seller.html` (laptop menu + sticky order panel, phone sticky basket bar, Add → − n + steppers over plain quantity boxes, extras section, two-column long lists + search, info tiles, UPI name); 10 new profile fields + 2 product fields; `tidy_profile`; the booking scope guard; review-screen fields; a 6-seller site gallery with render + screenshot scripts; `tests/test_s8_shop.py` (29 tests); SPEC changes; `docs/NEXT_SESSION_S9.md`.
- I changed / rejected: made it generic rather than Meera-shaped; added the scope guard, UPI display name, FSSAI and the no-"Verified" rule; moved email verification, a policy check and report/pause into session 9; set the M1-by-Nov-17 deadline.
- What checking caught: the tailor page scrolled sideways on phones (a grid column grew to fit the category chips; fixed with `minmax(0, 1fr)`); basket prices broke one digit per line next to long Hinglish names; the 44-item menu left a big empty column on laptops (now two columns + search); "Price starts from ₹300" repeated the "from ₹300" price (tidy-up drops it); the review page needed the "I've saved it" step in the browser check.
- Result: 333 passed, 2 skipped. All 6 gallery sellers checked at 375 and 1440 px with no sideways scrolling; full practice flow checked in the browser. Live Claude spend: $0.
- Next: M1 on the VPS by Nov 17; session 9 from `docs/NEXT_SESSION_S9.md`.

### Session 8.5 — 2026-11-15 — Real domain + mailbox wiring, proof-first copy
- Goal: M1 prep without a VPS: the contact form sending through the real `hello@launchwitness.com` mailbox; real email price; proof-first positioning.
- Asked Claude to: make SMTP env-only with 465 SSL and a 587 STARTTLS fallback, send one real contact-form message from a local run without printing the password, set the real email plan price, switch app-domain references to `launchwitness.com`, add a read-only "list my GoDaddy domains" script, and reorder the README + landing around proof (test order → Doctor → monitoring → generation last).
- Claude built: the fallback in `app/mail/smtp.py` (only when the SSL connection can't be made; never after login, so no double sends or password retries) + 3 tests; `scripts/list_godaddy_domains.py` + 3 tests; `EMAIL_PLAN_ESTIMATE_USD=23.88`; README pitch, landing headline "Is your shop actually ready for customers?", runbook step 0 (purchases done), PROGRESS, session 9 note.
- I changed / rejected: bought `launchwitness.com` + a 1-month Pro Light mailbox (not `.in`, not a seller domain: credit ran out); no DNS changes until the VPS arrives free on Wed Nov 18; demo on `meerasbakes.launchwitness.com`.
- What checking caught: the mailbox is GoDaddy Professional Email (secureserver.net), not Titan, while the planner still assumes Titan's DKIM name (open question); the old "M1 by Nov 17" deadline can't hold with a Nov 18 VPS; a mixed-case `LaunchWitness.in.` test case was missed by the first find-and-replace.
- Result: real contact-form email sent over port 465 (HTTP 200, no fallback needed). 339 passed, 2 skipped. Live Claude spend: $0.
- Next: session 9 (`docs/NEXT_SESSION_S9.md`), M1 on Wed Nov 18.

### Session 9F — 2026-11-15/16 (IST) — Claims made true, then accounts and multi-tenancy (Fable, finished by Opus)
- Goal: make every claim on screen true (Phase 1), then let many sellers use one app safely (Phase 2).
- Asked Claude to: Fable audited the app and fixed B1–B9/S2/S5–S8 (commit `d02a430`), then designed accounts: email-link sign-in, guest practice, team approval, one access gate, CSRF, host-only cookies, route classification. Fable hit its usage limit mid-Phase 2; Opus was asked to finish it without redesigning, make it green, write the access test suite and the frontend, and merge.
- Claude built: (Fable) `accounts.py`, `tenancy.py`, `agents/policy.py`, auth/admin routers, `request_guard.py`, `route_table.py`, models + migration; (Opus) the remaining test updates, `tests/test_s9_phase2_access.py` (52 tests incl. a generated owner-route matrix), the frontend (sign in, check email, confirm, My shops, account, team page, CSRF in `api.ts`, guest/pending banners, "Launch for real"), `seed_demo.py` on the admin token, checkpoint doc + screenshots.
- I changed / rejected: no claim flow other than guest → sign in; subdomains only; approval card shows $0; never name other builders.
- What checking caught: the policy check failed **open** in live mode (the fixture fallback answered "ok"); deleting a shop reset the per-user Claude cap; anyone signed in could burn another user's delete link; the account page showed a stale "pending" after approval (cached `/me`); the top-bar sign-in link was invisible on the dark bar; a lifespan test was touching the developer's real database.
- Result: 437 passed, 2 skipped; ruff, `tsc --noEmit` and the build clean. Live Claude spend: $0.
- Next: Phase 3 (order proof chain + check any address).

### Session 9F Phase 3 — 2026-11-16 (IST) — The order proof made real (Opus)
- Goal: make the differentiator real: prove each hop of an order separately, never call "accepted" "delivered", and let anyone check an address.
- Asked Claude to: evidence table; outside-in test order through the public form with an SSRF guard; separate hops (form → mail server → inbox or owner tap); HTTPS marker + certificate wait; authoritative DNS; report hop trace and "N of M proven"; shareable `/r/<token>`; daily test order; "Check any address"; WhatsApp "Send this order to the shop"; mailbox expiry warning.
- Claude built: `app/proof.py`, `app/checks/safe_fetch.py`, `app/routers/proof.py`, `AuthoritativeResolver`, `Evidence`/`TestTicket`/`ReportShare`/`AddressCheck` tables, `accept_order_form` (one form handler for customers and the checker), report hop trace + share panel + "Yes, I got it" page, landing check section; `tests/test_s9_phase3_proof.py` (40 tests).
- What checking caught: a real shop with the owner's own inbox showed "ready" on a mail server's "accepted" alone (now "Almost ready" until her tap); my headline edit briefly swallowed the "ready" branch (suite caught it); the landing section's heading was invisible on the dark background and had no phone gutter (screenshots caught both).
- Result: 477 passed, 2 skipped; ruff, tsc and build clean. Real network paths (SafeWeb, AuthoritativeResolver, IMAP) are unit-tested with stubs only: unproven until the VPS. Live Claude spend: $0.
- Next: Phase 4 (investigating Doctor), Phase 5 (design), Phase 6 (verification + VPS handover).


### Session 10 — 2026-11-16 (IST) — Deployable and safe for real users, before the VPS (Opus)
- Goal: make Wednesday's VPS deploy boring: run the full stack in Docker exactly as on the VPS, then data safety, the watchdog features, verification and a cold-start VPS guide.
- Asked Claude to: audit `deploy/` against the code, run the stack the production way locally (HTTPS, `DEV_MODE=false`, fakes, a mail catch-all) and prove cookies, guards, rate limits, restarts; SQLite done properly + tested backups; a startup self-check; legal pages; Renewals, zone hygiene, a dangling-CNAME finding; Playwright e2e + SECURITY.md + a secret scan of the history; `docs/NEXT_SESSION_VPS.md`.
- Claude built: `deploy/docker-compose.local.yml` + `deploy/README.md` (14 mismatches found and fixed or documented), Caddyfile.prod hardening, `app/singleton.py`, SQLite pragmas, `app/backup.py` + `backup_db.sh`/`restore_db.sh`, `app/selfcheck.py`, fixture-mode hold, `Legal.tsx`, `app/renewals.py` + team alerts, `app/zone_hygiene.py` + team page section, dangling CNAME, `e2e/` (4 flows), `test_s10_*.py`, `scripts/secret_scan.sh`, `docs/SECURITY.md`, `docs/NEXT_SESSION_VPS.md`.
- What checking caught: `foreign_keys=ON` exposed the admin demo delete leaving proof rows behind (fixed); the old restore would have replayed a stale WAL into a restored DB; the stack check's own token would have used up the admin's daily sign-in links on the VPS; a `.env` value with spaces before its comment could hide a leaked password from the leak check; the local compose loaded the real `.env` into a local container; a naive XSS assertion flagged escaped text (switched to an HTML parser); Git Bash path conversion broke the backup scripts on Windows.
- Result: 523 passed, 2 skipped; ruff, tsc and build clean; e2e 4/4 on the Docker stack and on the dev server; `check_m1.sh --local` all PASS; secret scan of repo + history clean. Live Claude spend: $0.
- Next: the VPS (Wed Nov 18) with `docs/NEXT_SESSION_VPS.md`.

### Session 10.5 — 2026-11-16 (IST) — What the owner found while testing (Opus)
- Goal: fix four problems found on the local Docker stack and gather the right details before a shop can go live, for real
  sellers, without changing any backend security rule.
- Asked Claude to: rewrite the landing for small sellers (Meera only as a demo shop), sign in first with guest practice as a
  secondary path and proper routing, an Orders page with WhatsApp to the customer and statuses, fix the blank preview, and a
  go-live checklist that only gates real launches. Mid-session: fix the cut-off hero headline and make the hero shape smoother,
  rounder, with more layers; restart Docker after the session was interrupted.
- Claude built: `sites/demo.py`, `Steps.tsx`, `Orders.tsx`, `GoLive.tsx`, `golive.py`, a new router + top bar, order status
  route + links, the preview link script + sandbox change, Profile fields/validators, owner confirmations, the Report's
  "Checked by you", e2e flows `e`/`f` (+ orders and the gate in `a`), `e2e/screens/` for screenshots, 4 new test files.
- What checking caught: the preview bug's real cause (a `srcdoc` frame resolves `#menu` against the APP's URL); a
  sandboxed frame without `allow-forms` refuses a form before any `submit` event, so the first fix never ran; Meera's sample
  offers delivery, so the gate correctly refused her without delivery areas; the hero was clipped because a fixed-height card
  centred content taller than short screens. The interrupted session left two files as blank bytes (restored from git and
  redone; every tracked file re-scanned).
- I changed / rejected: product photos deferred (no upload storage exists yet, despite the brief).
- Result: unit 607 passed, 2 skipped; ruff/tsc/build clean; e2e 7/7 on Docker and dev server; `check_m1.sh --local` all PASS.
  Live Claude spend: $0.
- Next: the Fable session, then the VPS (Wed Nov 18).

### Session 10.5b — 2026-11-16 (IST) — Landing: keep watching, Product menu, watch any address, a 3D hero (Opus)
- Goal: make the landing say clearly that we keep watching, add a product menu, a next step after Check any address, and a
  hero that means something, with every sentence matched to the code.
- Asked Claude to: a monitoring section from the real schedule, a Product mega-menu, "Watch this address" only if small and
  clean, and the hero first as a meaningful SVG stack, then (changed mid-session) a lazy three.js "witness" scene.
- Claude built: landing sections #proof/#watch/#security, `ProductMenu.tsx`, `app/watch.py` + `routers/watch.py` +
  `WatchedAddress`, `src/hero/scene.ts` + `HeroScene.tsx` + a rendered still, e2e flow `g`, screenshot run `s105b`.
- What checking caught: two landing claims true only in practice mode (own name, orders@ mailbox); the mailbox renewal is
  the team's, not the seller's; headless Chrome's software WebGL made the scene starve the page, which real GPU-less visitors
  would also feel (now: still image); the first scene looked washed out and its check unreadable (iterated on real-GPU
  screenshots: richer colours, lens turned to the camera, labels kept inside the card, phone bleed fixed).
- Result: see PROGRESS; scene 60 fps on Intel Iris Xe at 1917/1440/375; Live Claude spend $0.
- Next: the Fable session, then the VPS (Wed Nov 18).

### Session 10.5c — 2026-11-16 (IST) — Undo the 3D hero (Opus)
- The owner didn't like the three.js hero. Removed it (scene, still image, `three` dependency, its e2e checks and the loop
  recording) and restored the S10.5 SVG hero; everything else from S10.5b stays. The scene remains in git history (`820e824`).


### Session 11 — 2026-11-16 (IST) — Review and the investigating Doctor (Fable; entry written in S12)
- Goal: a P0 hunt over everything since Phase 1, then a Doctor that looks before it chooses a fix.
- Claude built: the `SafeWeb` limits (streamed, 300 KB, 20 s per page); `app/agents/investigator.py` (five read-only tools,
  at most 4 looks, code checks the answer, rule-based fallback labelled "standard"); three staged faults; the whole-system
  invariant test (`tests/test_s11_invariants.py`, 260 seeds).
- What checking caught: the model first told the seller to "check your mail password" (the mailbox is ours): the instruction
  for a refused sign-in is now always the code's. The invariant test's first version passed with zero alert emails sent.
- Result: 646 passed, 2 skipped. No e2e or screenshots that session.

### Session 11b — 2026-11-16 (IST) — Checks right for every website and mail setup (Fable; entry written in S12)
- Goal: every website and email setup gets a correct, plain answer; every failed check ends in a fix or exact steps.
- Claude built: `app/checks/mail_setup.py` (8 services, SPF walk, DMARC, DKIM never "missing"), `app/checks/web_setup.py`,
  `dns_resolver.lookup` with "our lookup failed", "couldn't finish" never passing, "keeps breaking" after 3 fixes a day, one
  email per problem, `docs/CHECKS_MATRIX.md`, an 18-test real-network run.
- What checking caught: 7 bugs from the real-network run (Zoho's SPF names, example.com's wildcard DKIM, an alias judged as
  its own domain, two trust-list mismatches, https→http, old fixtures that weren't really healthy).
- Result: 891 passed, 2 skipped. The UI didn't show the new fields yet (done in S12).

### Session 11c — 2026-11-16 (IST) — Pre-flight for the VPS (Fable)
- Goal: prove shop generation works with live Claude through the app, and remove hosting surprises before Wednesday.
- Asked Claude to: run Reader/Namer/policy/Doctor live under a $0.25 cap; trace DNS-before-TLS; a wildcard fallback; one
  approved real DNS write and undo; (if time) a tamper-evident proof log.
- Claude built: `scripts/preflight_live.py`, 3 new seller inputs + 5 policy cases with live fixtures, `tests/test_s11c_live.py`;
  `resolve_all` / `points_here`, the tls-ask DNS gate, `DNS_MODE`, `tests/test_s11c_hosting.py`, the guide's new sections;
  `scripts/preflight_dns_write.py`.
- What checking caught: the real write showed GoDaddy's two nameservers disagreeing for about 10 s, which the old one-server
  wait would have accepted; `reader_salon.json` was still a placeholder; a test pinned Claude's exact wording.
- I changed / rejected: Part 3 not started (budget). The new Namer reply did not replace the pinned fixture.
- Result: 919 passed, 2 skipped; strict live-fixture gate passes; live spend $0.056; write test 200/200/204/200, zone identical.
- Next: the VPS (Wed Nov 18), `DNS_MODE=per_shop`.

### Session 11d — 2026-11-16 (IST) — Tamper-evident proof log (Fable)
- Goal: the evidence behind every report claim must itself be checkable.
- Asked Claude to: chain every Evidence row by hash per shop, make evidence append-only, backfill old rows once, show a
  receipt on the shared report with a public verify, and say first if any of it was a bad idea.
- Claude built: `app/chain.py` (canonical JSON, `append`, `verify`, `backfill`, `purge`, ORM guards), `GET /r/<token>/verify`,
  the receipt line, `tests/test_s11d_chain.py` (32 tests), chain check added to the Session 11 invariant test.
- What checking caught: a time given in another time zone would have been stored as local digits and failed verification
  (now made UTC before hashing); two test set-up slips.
- I changed / rejected: said up front what the chain cannot show (a full rewrite, rows cut off the end, an old receipt can't
  be checked against a newer chain); none of that was added, as it is outside the brief.
- Result: 951 passed, 2 skipped; ruff clean; no live Claude, no DNS, no email.
- Next: the VPS (Wed Nov 18).

### Session 12 — 2026-11-16 (IST) — The UI for the checks and the Doctor, interactive landing, product photos (Opus)
- Goal: show on screen what S11–S11d built; make "How the proof works" and "We keep watching" interactive; product photos.
- Asked Claude to: post a short plan, say first if anything was a bad idea, merge each part with `--no-ff`, keep every claim
  on screen matching the code.
- Claude built: A: confidence tags, numbered steps, provider name, six distinct check states, the Doctor's trace as a
  timeline, "Describe the problem" (owner route, 5/day, words fenced and not logged), incident timeline (report + shared
  page), a fourth staged fault (parked page) and a 4-fault demo switch, receipt + Verify. B: hop track and example day with
  "Something breaks", copy pinned by `test_s12_landing_copy.py`. C: product photos (`app/photos.py`, Pillow, WebP ×2,
  EXIF/GPS stripped, in the database, served from the shop host, 24 tests). D: Docker stack, e2e, screenshots + recording.
- What checking caught: in fixture mode the saved Doctor conversation looked up `meera.localhost` on every shop, so its
  trace said "not allowed" (e2e); the landing's old `.hops` grid broke the report's hop line into a column (screenshot);
  a hop's panel opened and closed on one click (focus + toggle); the dot sat 15 px low on phones; the test order's form and
  inbox failures were given the "couldn't send the email" steps; "We tried 0 times"; a deleted item shifted photos onto the
  wrong item (positional rename); newer Chromium fails navigations to a bare 404 (e2e helper fixed).
- I changed / rejected (Claude said so first): pushed to the session branch, not `main` (the only branch this cloud session
  may push; GitHub's `main` is 90+ commits behind); the new Doctor fixtures are hand-written placeholders (no key in the
  cloud); "Something breaks" ends with no email, because the code doesn't email after a successful fix; photos live in the
  database, not as files, so backups and deletions cover them.
- Result: unit 1006 passed, 2 skipped; ruff, tsc, build clean; Docker stack rebuilt, `check_m1.sh --local` all PASS; e2e
  14/14 on the Docker stack (7 new flows); screenshots + a 20 s recording in `docs/screenshots/s12/`. Live Claude: $0.
- Next: capture the S12 fixtures on the laptop (`capture_doctor_investigation.py --s12`, cap $0.10), then the VPS (Wed Nov 18).

### Session 13 — 2026-11-17 (IST) — Live S12 fixtures, an email outbox, monitoring at 40 shops (Opus, laptop)
- Goal: reliability before the VPS day: no lost email, monitoring that scales, real Doctor fixtures.
- Asked Claude to: capture the S12 fixtures live, build a durable outbox, measure and fix monitoring for 40 shops, then a weekly digest and a public-resolvers check.
- Claude built: Part 0 (11 live fixtures, $0.0025; the capture script crashed on an unexpected `evidence` call, fixed). Part A: `app/outbox.py` + `Outbox` table, every sender moved onto it, sender job, reconcile, budget + priorities, admin card, honest sign-in/contact wording, the Orders email state, 21 tests. Part B: a 40-shop slow pretend world, measured first (quick 534 s, daily 670 s simulated; one hang holds everyone up), then a worker pool, per-shop slots on a one-minute beat, a per-check watchdog, a later inbox look, a shared GoDaddy limiter (quick ~163 s, daily ~300 s), 10 tests; SPEC capacity note.
- I changed / rejected: stopped the session after Part B (Part C and the Docker/e2e verification move to the next session). Claude flagged up front the risk of changing every email path the day before the VPS, and that a Python "watchdog" can stop waiting for a check but can't kill it.
- Result: unit suite 1037 passed, 2 skipped, 19 deselected; long S11 invariant profile (240 seeds) passed; ruff/tsc/build clean; Docker, check_m1 and e2e not run this session.
- Next: Docker + e2e (with the new "order while mail is down" flow), then Part C.

### Session 13b — 2026-11-17 (IST) — S13 verified on Docker + e2e, the VPS guide, public resolvers (Opus, cloud, unattended)
- Goal: prove S13's outbox and monitoring on the real stack the day before the VPS, and make the VPS guide followable cold.
- Asked Claude to: rebuild the prod-like stack, pass `check_m1.sh --local`, run e2e plus two new S13 flows, check restart
  behaviour in the logs, turn every failure into a test; set `SMTP_DAILY_LIMIT=450`; update the VPS guide; then the
  public-resolvers check.
- Claude built: `e2e/tests/i-s13.spec.ts` (order while practice mail is down -> retrying -> sent; sign-in while Mailpit is
  stopped -> "trouble sending" -> the link arrives), a scheduler-jobs line in `check_m1.sh`, the guide's "what changed"
  table, expected start-up logs, go-live checklist steps, email troubleshooting, the full production `.env` checklist and
  a 10-line smoke test; `SMTP_DAILY_LIMIT=450` + SPEC capacity (at most 360 shops per mailbox); Part 3: public resolvers
  as evidence on the daily run (8 tests, CHECKS_MATRIX rows, report card line).
- What checking caught: the S12 symptom e2e still expected the hand-written placeholder's "You said" (the live fixture
  doesn't echo); the new Orders e2e first failed because `page.goto` to the same hash URL doesn't reload the app (the
  outbox had sent the order 35 s after mail came back); the S11 invariant test listed the machine evidence steps and had
  to learn `public_resolvers`; one run of `test_godaddy_calls_stay_under_the_rate_limit` failed in a full run and
  passed every time after (timing under load: open doubt); a guide line claimed a "check your spam folder" hint that the
  sign-in page doesn't have (corrected).
- I changed / rejected: (unattended) Docker Hub worked; pip/npm inside the build needed the sandbox CA, so the image was
  built from a scratch Dockerfile copy (never committed) and the stack started with `up -d --wait` on that image.
- Result: unit 1045 passed, 2 skipped; ruff, tsc, build clean; `check_m1.sh --local` all PASS; e2e 16/16 (twice, before
  and after Part 3). Live Claude: $0. Not seen running: the daily public-resolvers look inside the app process (a shop's
  daily slot can be up to 24 h away; covered by unit tests).
- Next: the VPS (Wed Nov 18), `docs/NEXT_SESSION_VPS.md`.

### Session 13c — 2026-11-17 (IST) — pre-VPS test run on the laptop (Opus, laptop)
- Goal: run every check once on the laptop before the VPS; fix only what fails.
- Result: backend 1044/1045 in a full run under Docker+e2e load (`test_s13_scale.py` 40-shop timing), 10/10 alone;
  strict fixtures 1035 passed (scale file excluded, verified alone); ruff, tsc, build clean; Docker up; `check_m1.sh
  --local` all PASS; e2e 15/16 then h-s12 6/6 after the fix; secret scan clean; backup + restore OK, app healthy.
- Fixed: two S12 e2e asserts used the 5 s default while the reloaded report replays the run (box/incident hidden): 30 s.
  Added the sign-in "Can't find it? Look in your spam or promotions folder." line + e2e check.
- Open: Compose warns `"ztE" variable is not set` when reading the repo's `.env` — a `$` inside a value gets
  interpolated by Compose. On the VPS (`--env-file .env`) that value would be mangled: quote it with single quotes or
  write `$$`. Live Claude: $0.

### Session 14 — 2026-11-17 — a theme for every kind of home business (Opus, Claude Code on the web, unattended)
- Goal: the shop page is what customers and judges see; one template with three palettes made a bakery and a tailor look
  alike. Six themes, chosen by Claude (keys only), drawn by code, same safety layer and order path.
- Asked Claude to: build the theme system (tokens, fonts, hero/menu layouts, section order, placeholder art), let the Reader
  pick `theme` / `accent` / `section_copy`, add a picker on Review, keep every proof check working, verify and screenshot.
- Claude built: `sites/themes.py` (6 themes, 2–3 AA accents each, rule-based choice, contrast helper), a rewritten
  `seller.html` + CSS per hero/menu variant + SVG placeholder art, 10 self-hosted OFL font families subset to Latin + ₹ (≤ 58 KB
  per theme, `docs/FONTS.md`), `GET /api/themes`, `PUT /api/businesses/{id}/theme` (audited), the look picker with live
  thumbnails + private preview, editable headline / ordering line / real testimonials, a strict CSP on shop pages,
  `--theme-only` live re-capture in `capture_live_fixtures.py`, 5 new gallery sellers, `tests/test_s14_themes.py` (184 tests),
  `e2e/tests/j-s14.spec.ts`, screenshots of every theme at 375 and 1440 + a contact sheet.
- What checking caught: DM Serif Display, Hanken Grotesk and Instrument Serif have no ₹ glyph (swapped the first two; Instrument
  Serif only sets headlines, prices use Manrope: tested); "plan" in the kitchen keywords matched "plant"; the Reader's about
  paragraph shadowed the seller's own About text (her text now wins); the inline preview in the picker would have ticked the
  go-live "looked at your preview" box (new `inline=1` flag); two older tests pinned the old markup (h1 = name, `niche-food`).
- I changed / rejected: (unattended, decisions) see the PR description: hero line is the h1 only when the Reader gives one (else
  the shop name, as before); the three old palettes are gone; the CSP is new (none existed on shop pages).
- Result: backend suite, ruff, tsc and build clean; e2e 22/22 on the dev server (Docker flows skip); live Claude $0 (no key
  here): the theme values in the saved Reader replies are hand-written placeholders marked `_note`.
- Next: owner captures the theme fields live (`--theme-only reader:themes`), VPS smoke test Wednesday, then merge.

### Session 15 — 2026-11-17 — where a shop sells, how customers pay, what the order form asks (Opus, Claude Code on the web, unattended)
- Goal: real home sellers in India: a Pune baker delivers only in Pune, a candle maker ships across India. Customers must know where, when and how to pay before they order.
- Asked Claude to: list what exists, add only what is missing (selling mode, city, validated areas/PINs, fees, payment terms, cancellation, food marks, break, days off, daily limit), enforce every rule on the server, keep the address private, keep the checker's test order passing in every mode.
- Claude built: `sites/fulfilment.py` (every rule as pure functions), `Profile` fields (old profiles load with defaults; `selling_mode` drives the old yes/no boxes), new `Order` columns, `parse_order_form` rules (fulfilment choice, PIN/area, notice, days off, capacity, slots, totals from the menu), break refusal, UPI link/QR for the right amount with the order ref, order email lines, Orders page payment labels, go-live "fulfilment" item, shop sections that work in all six themes, Review inputs, privacy texts, `tests/test_s15_selling.py` (98), `e2e/tests/k-s15.spec.ts`, screenshots `docs/screenshots/s15/`.
- What checking caught: the shop's strict CSP blocks `fetch()` on shop pages (the e2e posts the form from the test instead); "missing data shows nothing" tests caught a payment line shown with no UPI/cash; the `selling_mode` is the source of truth so old tests that set only the yes/no boxes needed updating; a break date of today must reopen the shop.
- I changed / rejected: see PR description (decisions).
- Result: backend suite, ruff, tsc, build clean; e2e 22 passed + 1 skipped (Docker-only) on the dev server; live Claude $0.
- Next: owner re-captures Reader fixtures (`--theme-only reader:themes`, one run refreshes S14 + S15 placeholders), VPS smoke test, merge S15 after S14.

### Session 17 — 2026-11-19 — Logo, branded email, the first real shop launch, backups, deploy key (Opus, laptop)
- Goal: brand the app, deploy, launch the demo shop for real on GoDaddy DNS and prove it end to end; backups and a deploy key.
- Asked Claude to: make a transparent logo master and every icon, wire them into the app (not the shops), one copy change, one shared
  branded email layout, deploy, then watch the real launch step by step with evidence, check the proof chain, set up backups and a
  read-only deploy key.
- Claude built: `scripts/make_brand_assets.py` + `frontend/public/` icons + the header mark; `app/mail/layout.py` for every email; brand
  files served on the app host only; tests `test_s17_brand.py`, `test_s17_email_layout.py`, `test_s17_inbox_wait.py`.
- What the live run caught: the launch's inbox step called the unbuilt GoDaddy mailbox stub (fixed: sign in to our own inbox); GoDaddy's
  VPS resolvers answer some names wrongly (the app container now uses public DNS); my email layout made the IMAP body empty (fixed); the
  mailbox search index lags, so a test order could miss a 40 s window (now 120 s with a header scan, and the report says it's waiting).
- I changed / rejected: the logo isn't purple, so its real lime/ink colours were kept (lime button, not purple); DNS change on the app
  container only; asked for the longer wait + header scan; the restore test goes into a temp folder, not over the local stack.
- Result: shop live with a real certificate, 7/7 checks, the shared report verifies (intact); backend 1355 passed; secret scan clean.
- Next: demo video, README, brief PDF, submission.

### Session 19A — 2026-11-19 — Landing page motion pass (Opus, Claude Code on the web)
- Goal: make the landing page feel alive without changing its copy, colours, routes, ids or test ids.
- Asked Claude to: add motion to the landing only, on a PR, with before/after screenshots, a frame-time trace and a reduced-motion path.
- Claude built: `frontend/src/landing/*` (flow lines, promise beam, panel caps, motion CSS), hero assembly, proof pulse, check-address scan,
  security ticks; `scripts/shoot_s19.js`, `scripts/s19_verify.js`; notes in `docs/S19_LANDING.md`.
- I changed / rejected: reviewed the screenshots, merged it myself, then removed the headline letter-decode and the word-by-word fade
  (too busy) and fixed the security list layout (`a7b307e`).
- Result: landing only (the diff touches no routing, `api.ts`, backend or deploy files); deployed to the VPS the same day.
- Next: 19B re-checks everything on the laptop.

### Session 19B — 2026-11-19 — Test emails that never feel like fake orders, and a full re-check (Opus, laptop)
- Goal: a seller only gets a test email when she asked for one, and a test can never be mistaken for an order; then re-check
  everything, deploy and prove it live.
- Asked Claude to: audit every path that sends a test order, implement the rule, label test emails, keep the proof chain honest,
  merge 19A (already merged by me), run every check, deploy, and prove it on the live demo shop.
- What the audit found: the daily run and its re-check emailed a test order to the seller every day, and every test email used the
  new-order template ("[TEST] New order ... from LaunchWitness test", call and WhatsApp links to a fake number). Test orders were
  already hidden from Orders, the "new" count and capacity, and alerts were already once per problem.
- Claude built: `TestTicket.audience` ("check" for monitoring); `orders.test_audience` / `test_recipients`; monitoring tests go to
  hello@ only, with no "Yes, I got it" link (a tap there would wrongly prove her inbox); the result and the `imap_seen` evidence say
  "LaunchWitness's check mailbox"; a daily test missing from our own mailbox counts as "couldn't check" (our side, no alert to her);
  subject `TEST, not a real order: <shop> (<ref>) [<code>]`, a grey banner in the email layout, no customer links, no Orders link;
  real order emails unchanged. Landing/README/SPEC wording, judge Q&A, `tests/test_s19b_test_emails.py` (12 tests),
  `scripts/s19b_landing_check.js`, `scripts/admin_check_shop.py`.
- I changed / rejected: (owner review pending at the time of writing.)
- Result: backend 1361 passed and the invariants test updated for the new rule (the S13 timing tests fail the same way on unchanged
  `HEAD`); e2e 32/32 on Docker, 31 + 1 skipped on the dev server; landing 56/56 checks locally and live; `check_m1` all PASS on the
  local stack and on the VPS; live demo shop: manual check 7/7 with the new subject and banner, daily round 8/8 labelled as our
  check mailbox; chain intact; secret scan clean.
- Next: record the demo video; submit.

### Session 19C — 2026-11-19 — Landing hero performance (Opus, laptop)
- Goal: the hero after 19A was slow and janky; make it smooth without changing its look, copy, colours or any other page.
- Asked Claude to: measure first (Playwright + CDP traces at 1440 px and at 390 px with 4x CPU throttle), fix the causes, show
  before/after numbers and screenshots, run every check, commit, deploy and re-check live.
- What the measurements found (each confirmed by switching it off alone): the line drift animated `transform` with % on `<svg>`
  elements, the small dot's drift was a CSS transform on an SVG `<g>`, and the scroll cue animated `transform-origin`, so none
  ran on the compositor (style recalc every frame); SMIL dots and the ring ball repainted full-size SVGs every frame; the
  card's `borderRadius` was animated on scroll (whole-card repaint per frame); two `useScroll({target})` re-measured layout on
  every scroll event; framer called `getBBox` on three `motion.` SVG shapes at load; ~22 full-size `will-change` layers. React was
  not a cause (0 commits during idle, scroll and mouse moves).
- Claude built: compositor-only loops (HTML wrappers, `translate` for breathe, dots and ring ball as transform Web Animations from
  path points computed in JS), four small scaling corner pieces instead of the animated radius, `useEdgeProgress` (scroll read once
  per frame in framer's read phase, element measured on resize only), one pause switch for every hero loop (off screen or covered),
  one element per pebble, lite hero on phones / low-power devices. Files: `Landing.tsx`, `landing/*`, two rules in `styles.css`.
- Result (median of 2 runs, untraced; before -> after): desktop idle main thread 37-47% -> 2.5-2.8%, scroll 20 fps -> 97-103 fps
  (120 Hz screen), frames > 50 ms 120-159 -> 7-11 of ~830 (no main-thread task > 25 ms during scroll; the rest are raster of the
  dark panel coming into view); phone x4 idle 98% -> 9-13% with the hero in view and 0.1-0.2% scrolled away, scroll 9 fps -> 33-44 fps,
  frames > 50 ms 193-197 -> 8-17, long tasks after load > 100 ms 4-6 -> 3, CLS unchanged (0.026 desktop / 0.005 phone).
  tsc, build, landing pytest 17/17; e2e 26/32 on full Chrome, the 6 failures are the shop `/favicon.ico` 404 (not landing).
- Next: demo video; optionally give shop pages a favicon.
- Deploy confirmed (owner, start of 19D): `65d07e3` pulled and rebuilt on the VPS, health ok.

### Session 19D — 2026-11-19 — View shop, edit after launch, New badge, safe live edits (Opus, laptop)
- Goal: (1) a way to open each shop from My shops; (7) let a seller edit a LIVE shop, add items and mark them New,
  without ever showing customers unconfirmed payment details or unchecked words.
- Asked Claude to: ship View shop on its own first (commit, deploy, confirm live), then Part 7 in the owner's order: (a) the
  WhatsApp/UPI overlay (money first), (b) add item + New badge + Edit shop, (c) policy re-check with a pending copy and Team
  approval; commit after each green step; hard stop 1:00 AM IST.
- Claude built: `live_url` (owner-only, server-built) + View shop / Preview on My shops (`ShopLink` reused); `app/sites/live_contact.py`
  (customers see the last confirmed WhatsApp / UPI on every shop page, order form and thank-you UPI link until she confirms the
  new one; My shops asks her to); `app/sites/newness.py` (`NEW_BADGE_DAYS = 15`, `new_until` server-clamped, badge on day 15,
  gone on day 16) + the badge and a "New on the menu" line in all six looks; Edit shop button, "Save changes" -> "Your shop is
  updated"; group suggestions; `edit_hold` + `apply_profile` (a live shop's changed words go through the go-live policy check,
  fail closed; held -> pending copy, shop stays live with the approved version; Team page Publish / Discard edit); every save
  logs which fields changed (names only). VPS docs: user `lwadmin`. `scripts/hero_scroll_trace.js`.
- Audit before Part 7 (owner asked): edits already reached the live shop at once; a changed UPI went to customers before she
  re-confirmed it; the policy check ran only at launch.
- I changed / rejected: badge window 14 -> 15 days (one constant, tested on day 15/16); order of work (View shop shipped alone first).
- Result: backend 1417 passed + the reader-schema test fixed after the full run (136/136 on the affected files); the two S13
  timing tests fail on this laptop as before (one also alone); ruff, tsc, build clean; e2e 35/35 on the Docker stack (incl. 3 new
  S19D flows); screenshots `docs/screenshots/s19d/` (My shops, edit screen, shop with a New item in bakery + kitchen, 390/1440).
  Deployed twice as `lwadmin` (`131bec2` View shop alone, then `529b472` Part 7): health ok, served bundle = local build, demo
  shop unchanged (marker, no badge), shared report `/verify` intact (242 rows). Hero trace on the live site: see PROGRESS.
- Next: owner clicks View shop / Edit shop live and adds "Mango cake" on camera; demo video; submission.

### Session 20A — 2026-11-19 — Private UPI, "customer says paid", each shop's signature (cloud)
- Goal: payments the owner can trust without a gateway; shops that don't all look alike.
- Asked Claude to: hide the UPI ID until a real order; let a customer say they paid (UTR + optional screenshot) as a claim the
  owner checks; give every shop its own motif and gentle interactions without breaking the safety layer.
- Claude built: `app/payclaims.py`, `PaymentClaim`, `/order/<token>` status page + `POST /order/<token>/paid`, owner Orders
  "Customer says paid" + screenshot route, 30-day purge; `app/sites/motifs.py` (18 motifs x 3 arrangements, by code from the
  name), `fx.js`/`fx.css` (basket fly, quick view, sticky category bar), look-picker thumbnails; tests + 2 e2e flows; `docs/S20.md`.
- I changed / rejected: merged PR #18 on GitHub; the laptop review (20B) followed.
- Result: details and numbers in `docs/S20.md`. The cloud couldn't run Docker/e2e.
- Next: review and verify on the laptop.

### Session 20B — 2026-11-20 — Review, fixes, verification, deploy (Opus, laptop)
- Goal: check 20A's decisions before going live; verify everything the cloud couldn't; deploy.
- Asked Claude to: confirm the real change set (no landing/routing/proof/deploy files), review the status page, pay-on-delivery,
  the motif opacity and every changed test (before/after), then apply 8 fixes, verify fully and deploy if all green.
- Claude found: main already held the merge (`d8e01bc`); the status token was stored raw; the page showed the full name;
  one changed test (`both_changed_twice`) had lost its positive UPI check; no test pinned pay-on-delivery; the motif was .08
  (docs said .09) and near-invisible; the privacy text missed the team's logged access to a screenshot.
- Claude built: the 8 fixes, each with a test and its own commit; a signature strip under the hero (opacity .3, no text on it);
  `/favicon.ico` 204 on shop hosts; `check_m1.sh` SIGPIPE fix (false FAIL on the 66 KB shop page; false PASS risk on the
  git-history password scan); e2e expectations for the first name; the screenshot e2e fetch moved into the page (Windows).
- I changed / rejected: chose "merge all" and the fix list; asked for the motif out of the text area rather than raised behind it;
  the real test order is left for the morning, together.
- Result: backend 1581 passed + 1 updated test passing (`test_m2_site`, first name), 3 skipped; the two S13 timing tests fail
  on this laptop as before (also alone); ruff, tsc, build clean; Docker prod-like stack + `check_m1.sh --local` all pass
  (incl. the shop marker); full e2e 37/37 on a fresh local DB (an earlier run had a timing race in `h-s12` "Checking now.",
  unrelated code, passed in the other runs); secret scan clean. Deployed `2940687` as lwadmin: health ok; demo shop has the
  marker, no UPI ID/QR, strip + basket work, no console/CSP/HTTP errors (bundled Chromium and full Chrome, 390 + 1440),
  favicon 204; "Run checks now" 7/7 proven; shared report `/verify` intact.
- Next: the real order with the owner; demo video; submission.

### Session 21 — 2026-11-20 — Items sold the way she sells them, link previews, Share my shop, demo strip (cloud)
- Goal: real menus (sizes, packs, minimums, a colour choice, "sold out today") without Claude ever writing page code.
- Asked Claude to: extend the Reader's per-item keys (code validates and draws them), the order form and totals, the
  checker's test order, owner tools; add Open Graph tags, a share line + QR poster; eight demo shops on a landing strip.
- Claude built: `app/sites/items.py`, `orders.order_lines`, option rows in all six looks, `ItemSelling.tsx`, `SoldOut.tsx`,
  `PUT .../sold-out`, `render.share_view`, `/poster`, `landing/DemoStrip.tsx`, `scripts/make_demo_thumbs.js`; 97 new tests,
  `r-s21.spec.ts`; `docs/S21.md` (audit table + 12 decisions). Fixed its own strip regression (frame loop ran off screen).
- I changed / rejected: merged PR #19; left the Reader's token budget and the placeholder re-capture for the laptop.
- Result: 1675 passed + 2 skipped (sandbox), e2e 41 + 1 skipped on the dev server; no Docker in the cloud.
- Next: laptop review, live re-capture, Docker, deploy.

### Session 21B — 2026-11-20 — Review, Reader budget, live fixtures, strip pictures, deploy (Opus, laptop)
- Goal: check S21, fix its flagged items, verify everything live, deploy before the 3 PM cut-off.
- Asked Claude to: review PR #19 (no proof/chain/deploy changes), raise the Reader to 3000 tokens and never save a cut-off
  reply, fix the clock-dependent outbox test, re-capture the placeholders live (cap $0.25), fix the strip's broken images at
  the root and show laptop frames on desktop, run every check, merge + deploy, live checks.
- Claude found: the PR was already merged; the only proof change (`find_order_form` without boxes) is still guarded by the
  checker; Meera's live reply used 1490 output tokens (old cap 1500); the outbox test failed in the last 15 min of the UTC
  day; a missing thumbnail answered 200 with the app's page (an S21 test asserted it); live replies changed four tests and
  exposed a real photo bug (a photo was dropped when the Reader moved "1/2 kg" out of an item's name); a crochet e2e saw a
  stale in-memory menu after a hash-only navigation.
- Claude built: `ClaudeCutOff`, `CLAUDE_READER_MAX_TOKENS`, `reader.LONG_MENU`, `test_s21b_reader_budget.py` (20-item
  fixture); frozen-clock outbox test at 5 hours; `main.FILE_LIKE` 404; laptop frames + `<picture>`, two thumbnail sizes;
  `photos.match_item` coverage over real words; e2e strip-picture test at 390/1023/1024/1440.
- I changed / rejected: set the plan, cut-off and budget; kept "per piece".
- Result: backend 1684 passed, 3 skipped (S13 scale deselected); strict live gate 46/46; ruff, tsc, build clean; Docker
  prod-like + `check_m1.sh --local` all pass; Docker e2e 42 passed + the crochet flow passing after its fix (43/43);
  secret scan clean; hero trace no worse than main. Deployed `5a03c34`; VPS `check_m1.sh` all pass; live: strip pictures
  (phone 390 / laptop 960), 8 demos open, basket maths right, no UPI ID, og tags, HTTPS both hosts, no console/CSP errors,
  manual check 7 of 7 through the inbox, `/verify` intact (366 rows). Claude API this session: $0.2134.
- Next: the real UPI order with the owner; Meera's live menu (one truffle item with sizes) if the owner wants it on camera.

### Session 22 — 2026-11-20 — Final: hero copy, demo WhatsApp page, custom orders, submission docs (Opus, laptop)
- Goal: last feature deploy before the 6:30 PM IST cut-off, then submission docs and files (10 PM IST).
- Asked Claude to: new landing hero copy; a safe WhatsApp button on demo shops; custom orders (note + one reference photo
  through the existing upload gate); verify everything, deploy, then write the judge-facing docs and build the zip/PDF.
- Claude built: the hero (one H1, an H2, new description and meta); `/demo/<slug>/whatsapp`; custom orders end to end
  (Reader flag from her words, Review toggle, form fields shown only for ordered custom items, JS-off multipart, photo
  re-encoded with no metadata, owner-only route, Orders page, email, thank-you, WhatsApp line, privacy, 30-day purge,
  demo items); 28 + 12 backend tests and 3 e2e flows; Windows-safe transcript scripts; brief, judge Q&A, submission text.
- I changed / rejected: rejected the rewritten README (kept the previous one). Truffle merge and the real UPI and
  photo-cake orders stay with me (they need my sign-in and phone).
- Result: all checks green (one flaky e2e passed on rerun), deployed `a1def82`, live checks green, 7 of 7 proven.
- Next: submit on HackerEarth.

### Session 23 — 2026-12-06 — Shop looks redone: real photos, five new looks, eleven demos (Opus, cloud)
- Goal: make the demo shops look like real, distinct businesses (not generic AI templates) without breaking anything.
- Asked Claude to: redesign every template, add more of them, design each for its kind of business (cake shop, candles,
  yoga, tailor...), add real photos, put the new shops in "See shops made with LaunchWitness", show screenshots before any PR.
- Claude built: five looks (`patisserie`, `boutique`, `glow`, `wellness`, `botanical`) with their own hero layouts
  (editorial, frame, cover, arch, collage), a `tiles` menu, fonts, accents (all AA), motifs and placeholder drawings;
  `scripts/make_demo_photos.py` + 123 credited Commons photos; `/demo/<slug>/photos/<file>`; three new demo shops; the
  look picker draws the new layouts; strip thumbnails re-made.
  Then, on request: "Common questions" (only from her own data; her own sentence quoted for the restaurant question)
  and a "Get in touch" band on every shop page (`app/sites/faq.py`, `tests/test_s23_faq.py`).
  Then "Design my shop" (Claude suggests look/colour/drawings/page order/headlines, code checks, owner accepts), the
  Reader picking drawings, real pictures in the look picker (`app/agents/designer.py`, `tests/test_s23_designer.py`,
  `e2e/tests/t-s23.spec.ts`).
- I changed / rejected: approved Wikimedia Commons as the photo source; asked for no session transcript in the replay;
  chose automatic-only FAQ answers and a buttons-only Get in touch (no contact form).
- Result: see PROGRESS.md (S23) for the checks run.
- Next: owner review of the screenshots, then PR.


### Session 24 — 2026-12-07 — Buy, book or join: pages that fit the business (Opus, cloud)
- Goal: every generated shop page fits what the business does (food: basket; tailor/boutique: booking request; yoga:
  classes, batches, videos), FAQs that make sense, a shorter Describe form, a working Product menu and a demo gallery.
- Asked Claude to: fix and route the Product menu, send "See a demo shop" to all demo shops, update "Who it's for",
  make FAQ questions sensible ("Where do you ship?", nothing about shipping on a yoga page), make tailoring a booking,
  give yoga courses, batches and session videos, split Describe into parts with no fixed business-type list, use Claude
  properly, break nothing, open a PR and not merge it.
- Claude built: `app/sites/offering.py` (per-item sold_as, page words, batches, video links); Reader schema/prompt +
  owner's answer settling the keys; booking requests and home visits through the order pipeline and email; FAQ rewrite;
  video cards with click-to-play and a conditional CSP; Describe in five parts; Review fields; `#/demos` gallery; Product
  menu + "Who it's for"; Orders labels; demo shops updated; 39 backend tests + 7 e2e flows; screenshots `docs/screenshots/s24/`.
- I changed / rejected: chose owner-pasted video links, booking requests (no calendar), a new gallery page, PR without merge.
- Result: see PROGRESS.md (S24).
- Next: owner reviews the screenshots and the PR, then merges; re-capture the Reader fixtures live for the new keys.

### Session 23b — 2026-12-08 — Mystery shopper (Opus, cloud) — checkpoint after feature 1
- Goal: before the Dec 11 finale, a daily "first-time customer" visit to every live shop that finds what would stop or
  confuse a customer, with code-confirmed facts first and Claude only as a cheap, capped second opinion.
- Asked Claude to: read the codebase, write a plan (`docs/S23.md`), wait for OK; then build the mystery shopper and
  stop at a checkpoint with the full suite green and exact VPS deploy steps.
- Claude built: `app/agents/mystery.py` (page reader, code comparison, order journey reusing the daily test order,
  should-be-refused test orders, one cleaned Claude call with its own daily cap, one email per blocking problem), the
  daily hook in `monitor/scheduler.py`, the team's "Run mystery shopper now", the staged `price_mismatch` fault, the
  report card, 4 fixtures + a capture target, 50 tests, CHECKS_MATRIX section 6.
- I changed / rejected: Claude-only findings may never block or email; the mystery shopper must re-use the daily test
  order (one test email a day); should-be-refused orders must not touch customer limits and are audited as tests;
  feature 2 only after the checkpoint; weekly summary and customer reports postponed.
- Result: see PROGRESS.md (S23b).
- Next: deploy feature 1 on the VPS (owner), then feature 2 (Claude's own design).

### Session 23b part 2 — 2026-12-08 — "Designed for you by Claude" (Opus, cloud)
- Goal: let Claude design a shop's own look without ever writing HTML or CSS, safely enough for the finale.
- Asked Claude to: verify "Design my shop" end to end and fix bugs; add a custom design spec path (palette, fonts from
  the self-hosted list, new heroes, cards, radius, spacing, order, drawings, headlines, reason) validated by code, drawn
  through CSS variables only, previewed before applying, 3 versions a day, own cost cap, plain fallback wording.
- Claude built: `sites/design_spec.py` (checks + AA nudge), `agents/design_custom.py`, two routes + preview, the profile
  field and card column, four hero layouts + `custom.css`, the Review card (`CustomDesign.tsx`), 4 fixtures + a capture
  target, 83 tests, one e2e flow, screenshots `docs/screenshots/s23b/`, CHECKS_MATRIX section 7.
- Found while checking: the split-image hero ran 286 px past a 1440 px window (its edge trick measured its own column);
  the hero now spans the window from the page column. The page-order buttons would have switched a custom design off:
  they now keep it.
- Result: see PROGRESS.md (S23b part 2).
- Next: owner reviews and deploys `s23`; live capture of the placeholder fixtures on the laptop.


### Session 25 — 2026-12-08 — "Design a whole new page for me" (Opus, cloud)
- Goal: let Claude design a shop page's whole layout and styling (owner-approved scope change), safely enough for the
  finale: Claude only places code-rendered slots in allowlisted HTML and writes allowlisted CSS; behind a flag.
- Asked Claude to: write a plan with every rule (`docs/S25.md`), wait for OK, build it one green step at a time, keep the
  flag off and deploy nothing until e2e and docs are green; finish in a second sitting when the first ran out of budget.
- Claude built: slot macros (standard page byte-identical), the HTML/CSS allowlist sanitizer and canonical writer, the
  page drawn inside our one order form with checks on the page as drawn (slots, marker, mystery-shopper parity), the
  strong-model call with its own daily cap, four fixtures (one hostile), make/preview/use routes (3 a day, audited), the
  Review button and card, 151 backend tests, e2e `w-s25` at 390/1440 with a computed-contrast check, screenshots
  `docs/screenshots/s25/`, CHECKS_MATRIX section 8.
- Found while checking: with the flag on, the S23b button is renamed, which would have broken `v-s23b` on the day the
  flag goes on; the spec now accepts both names.
- I changed / rejected: approved the scope change and all five plan defaults (palette + menu keys, every slot required,
  no browser on the server, no retry, hand-written fixtures captured live on the laptop); hard stop Dec 10, 6 pm IST.
- Result: see PROGRESS.md (S25). Backend suite, ruff and the whole e2e suite green with the flag on.
- Next: owner captures the three fixtures live, reviews the screenshots, decides on the flag.

### Session 25 (second checker fix) — 2026-12-09 — real model CSS passes when safe (Opus, cloud)
- Goal: the S25 page-design checker refused all three live replies twice (run 2: `cursor`, `max-width: 1200px`,
  `width: 12px`), one problem per paid call. Make it accept ordinary layout CSS without weakening safety.
- Asked Claude to: report ALL violations (normal runs and `--recheck`), widen the allowlist to normal layout and
  typography with sane bounds, keep every hiding/covering/injection block, explain "page was not drawn", test every
  rule plus injections and one big realistic page, make the prompt match the allowlist exactly; no paid calls.
- Claude built: `site_design.problems()` + `Refused.problems`; one property table (`PROPS`) by what a selector styles
  (decoration / box / slot / photos / hook); lengths with calc/min/max/clamp of plain lengths; the prompt's rule list
  written from that table; slots on their own layer; code-drawn button/badge colours pinned; `not_drawn_reason`;
  the capture tool prints every problem one per line; `tests/test_s25_real_css.py` and additions.
- Found while checking: the number parser stopped at three digits (`1200px` refused); a design's `.btn { color }` or
  `a { background }` could beat `.btn-primary` / `.btn-wa` / the New badge on specificity (pre-existing contrast gap,
  now closed with `!important` pairs a design can't write); a decoration wider than the screen could stretch a grid
  row and cut off the slot beside it (now bounded).
- Result: see PROGRESS.md. S25 + S23b 526 passed, full backend suite 2588 passed / 2 skipped, ruff clean, e2e `w-s25` green with the flag on, a big realistic page
  passed a browser check at 390/1440. Flag still off, nothing deployed.
- Next: owner runs the free `--recheck` on the run-2 replies; live capture only for what still fails (ask first).

### Session 26 (Fix 3) — 2026-12-09 — "Describe the problem" becomes "Ask about your shop" (Sonnet 5, laptop)
- Goal: S26 Fix 3 only — the last of four independent finale-stability fixes, behind `ASK_ENABLED` (default on).
- Asked Claude to: a chip maps straight to an area (no Claude call); free text gets one strong-model understanding
  call with its own cap, falling back to plain keyword rules (English + Hinglish) over the cap / when unavailable /
  on unreadable JSON twice; a question is answered at once by code; a problem starts a check run scoped to the area
  (site/security/wrong-page, emails, menu/prices via the mystery shopper's own code checks, or every check for
  "unsure"); `/describe-problem` stays byte-for-byte unchanged as the flag-off fallback.
- Claude built: `app/agents/ask.py` (classification + keyword fallback + scoped-check selection + code-template
  question answers + the menu/price-only check runner reusing the mystery shopper's `compare`/`compare_full_page`),
  `POST /api/businesses/{id}/ask`, `ASK_ENABLED`/`ASK_DAILY_USD` settings, a shared daily quota with
  `describe_problem`, `Report.tsx`'s `AskBox` (same four chips, a code-built answer card), 19 backend tests,
  `docs/CHECKS_MATRIX.md` §6 additions.
- I changed / rejected: chips always force `kind="problem"` (never a Claude call, never ambiguous); an unknown
  `kind`/`area`/`topic` the model returns is dropped rather than trusted; `menu_prices` never places a test order at
  all, since comparing the already-open page needs no order journey.
- Found while checking: `h-s12.spec.ts`'s "the symptom box answers" was flaky because the unscoped run included the
  test order's inbox wait; scoping the chip's run to just the address + padlock checks fixed it (3/3 clean runs).
- Result: full backend suite 2663 passed / 3 skipped / 19 deselected; ruff, `tsc`, `npm run build` clean; `h-s12`
  e2e 6/6 on the dev server; a throwaway viewport check (390/1440) showed no sideways scroll or console errors.
  Docker Desktop wasn't running on this laptop, so the prod-like stack and `check_m1.sh --local` were not run this
  session — do that before deploying.
- Next: owner runs the Docker/check_m1 verification, reviews, merges `s26-fix3` and deploys the whole `s26` branch.

### Session 27 — 2026-12-09 — "Ask about your shop" becomes a real Q&A assistant (Opus 5, laptop)
- Goal: the last code change before the Dec 11 finale. Correctness over features: Claude understands ANY question
  in its own words and answers it properly from real facts, and when the question describes a problem it still runs
  S26's matching checks and then answers from their results. The UI stays Q&A, not a chat app. Behind
  `ASK_ASSISTANT_ENABLED` (default on); off = S26 Fix 3 exactly.
- Asked Claude to: build a help sheet about the app with every line verified against the real code; hand Claude her
  shop, its real check status and her own recent thread as fenced DATA; make ONE call answer the question (strict
  JSON, strong model, `max_tokens` 500, one retry) and a SECOND call write the final answer from a scoped run's
  results; clean every reply in code; store the thread owner-only with a 7-day purge; fall back honestly on every
  failure; test all of it on fixtures, and add a live eval the owner runs herself.
- Claude built: `app/agents/help_sheet.py` (23 sourced sentences + a test that every `#/` page it names is a real
  route of `App.tsx::parseRoute`), the S27 half of `app/agents/ask.py` (knowledge blocks, both prompts and schemas,
  `clean_reply`, `code_card`, `AskTurn` storage, `finish_turn`, the purge), `AskTurn` in `models.py` +
  `tenancy.py` + the daily job, `ask_assistant_flow` in `routers/report.py` and `ask_turns`/`ask_left`/
  `ask_assistant` on the report payload, `AskThread` in `Report.tsx` with live steps and one code-built action
  button, the Spam line on "Yes, I got it", 36 backend tests, 4 e2e flows, `scripts/ask_eval.py`,
  `docs/CHECKS_MATRIX.md` §6 (S27 subsection).
- I changed / rejected: a chip now always forces its own area even if the model reads it as a question (a chip IS a
  symptom description and code knows its area exactly) — without this, fixture mode answered a chip as a question
  and ran no checks at all; the thread rides on the existing `GET /report` payload rather than a new route, so
  there is one poll loop and no new `route_table.py` entry; the ask box no longer hides while a run is in flight,
  because otherwise the live steps it exists to show are invisible; the app's own address is kept by the reply
  cleaner alongside her own values.
- Found while checking: the guest key was truncated to 32 chars when a turn was written but not when it was read
  back, so a guest workspace's own thread and daily count were always empty (caught by 7 failing tests, fixed with
  one `who_of` helper used on both sides); `shop_facts` printed "Delivery ₹80 to " with a trailing "to" when she has
  no listed areas, and an empty "Payment:" line when she hasn't set terms — both now say what is actually true.
- Result: full backend suite 2699 passed / 3 skipped / 19 deselected; ruff, `tsc`, `npm run build` clean; e2e 67
  passed / 4 skipped on the dev server (one `r-s21` landing-strip image assertion failed under the loaded full run
  and passed on its own re-run — a lazy image's `complete` flag, unrelated to S27). Live Claude spend: **$0.00**
  (fixtures only); `ask_eval.py --dry-run` prices the optional live eval at $0.33 for 28 questions.
- Next: owner runs the Docker prod-like stack + `check_m1.sh --local` before deploying, and (optionally) the live
  eval to judge the answers.
