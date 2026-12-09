# Checks matrix (S11b)

Every scenario we can meet → what we show → how sure we are → what the Doctor may do → the test that proves it.

- **Sure:** `seen` (we read it) · `not seen` (we looked, it wasn't there) · `couldn't check` (our lookup failed, or it can't be looked up).
- **Shown as:** ✓ good (`ok: true`) · ✕ a real problem (`ok: false`, the only kind that sends a "Watch this address" email) · – a note or "not sure" (`ok: null`).
- **Doctor:** *explain* = plain words plus the email service's own steps, nothing offered or applied · *fix* = a playbook fix, our shops only · *needs you* = exact plain steps for the owner.
- Tests live in `backend/tests/`. `matrix` = `test_s11b_matrix.py`, `providers` = `test_s11b_doctor_providers.py`, `network` = `test_s11b_network.py`, `gaps` = `test_s11b_gaps.py`.
- Code: `app/checks/web_setup.py` (websites), `app/checks/mail_setup.py` (email; the one provider table is `SERVICES`), `app/checks/dns_resolver.py::lookup` (every answer carries ok / no record / no such name / *our lookup failed*).

## 1. Any website ("Check any address", "Watch this address")

Outside sites are **explain only**: no fix is ever offered or applied (`matrix::test_check_any_address_only_explains`).
All rows below are proven by `matrix::test_website_matrix` unless another test is named.

| Scenario | What we show | Sure | Shown | Doctor |
|---|---|---|---|---|
| Name doesn't exist | The address doesn't lead anywhere: this name isn't set up on the internet. | not seen | ✕ | explain |
| Name exists, no website address | The name exists, but it doesn't lead to a website server. | not seen | ✕ | explain |
| **Our** DNS lookup failed | We couldn't read this just now (the problem was on our side, not theirs)… | couldn't check | – | none |
| Resolves, nothing answers in time | The name leads to a server, but nothing answered in time. | seen | ✕ | explain |
| Resolves, secure connection refused | The name leads to a server, but it didn't accept a secure connection. | seen | ✕ | explain |
| http only, no https | This site answers only on plain http, with no padlock: browsers warn visitors that it is not secure. | seen | ✕ | explain |
| https sends visitors back to http | The secure address sends visitors back to plain http, with no padlock… | seen | ✕ | explain |
| http → https redirect | Visitors who type the address without https are sent to the secure site. | seen | ✓ | none |
| http also served, no redirect | The site also answers on plain http without sending visitors to the secure version. | seen | – | explain |
| Certificate expired | The security certificate has expired, so browsers show a warning instead of the site. | seen | ✕ | explain |
| Certificate for another name | The security certificate belongs to a different name, so browsers show a warning… | seen | ✕ | explain |
| Self-signed certificate | The security certificate was made by the site itself, not by a trusted authority… | seen | ✕ | explain |
| Untrusted root | The security certificate comes from an authority browsers don't trust… | seen | ✕ | explain |
| Not valid yet / other certificate failure | …isn't valid yet… / …didn't pass our check, so browsers are likely to show a warning… | seen | ✕ | explain |
| Page opened but a second handshake disagreed | (no certificate claim; the page result stands) | seen | ✓ | none |
| Valid certificate, ≥ 14 days left | The security certificate is good for N more days. | seen | ✓ | none |
| Valid certificate, < 14 days left | The security certificate runs out in N days. | seen | ✕ | explain |
| 200–399 | The home page answered over a secure connection (code N). *(never "your site works")* | seen | ✓ | none |
| 401 / 403 / 429 | The site answered securely but turned our check away (code N). It may still open for ordinary visitors. | couldn't check | – | none |
| Other 4xx | The site answered securely, but its home page wasn't there (code N). | seen | ✕ | explain |
| 5xx | The site answered securely, but with an error on its side (code N). | seen | ✕ | explain |
| Too many / looping redirects | The address keeps sending visitors on to another page without ever arriving (too many redirects). | seen | ✕ | explain |
| Redirect to another host | …(after sending us on to other.example) | seen | ✓ | none |
| Redirect to something we don't open | The address sends visitors on to a page we don't open (not secure, or not public), so we stopped there. | couldn't check | – | none |
| Private network address | That address points to a private network, so we won't open it. | couldn't check | – | none |
| Answer broke off | We reached the server, but the answer broke off before we could read it. | couldn't check | – | none |
| Slow (> 5 s) but answered | It answered, but slowly (about N seconds). Visitors may give up waiting. *(never "broken")* `matrix::test_slow_is_never_called_broken…` | seen | – | explain |
| www and bare name: one opens, one fails | A opens, but B doesn't, so visitors who type that one won't arrive. `matrix::test_www_and_the_bare_name_disagreeing` | seen | ✕ | explain |
| www not set up at all | A opens, but B isn't set up, so visitors who type that one won't arrive. | not seen | – | explain |
| HSTS present | It tells browsers to always use the secure version (extra protection). *(absent = no line at all)* | seen | ✓ | none |
| International name (`xn--…`) | Shown readably (bücher.example) in every sentence and as `shown_as`. `matrix::test_international_names_are_shown_readably` | — | — | — |
| Dangling alias | Possible dangling record: … points to …, which doesn't exist. `test_s10_watchdog.py` | seen | ✕ | explain |

How a failed handshake is named: `matrix::test_why_a_secure_handshake_failed`. The plain-http look is one pinned request with nothing followed and
the same private-network guard: `matrix::test_plain_http_look_is_one_pinned_request_with_nothing_followed`.

**Our own shops** keep the stricter rule: the page must carry the shop's `lw-shop` marker, so a parked or wrong page fails
(`test_s9_phase3_proof.py::test_https_needs_the_shop_marker`).

## 2. Email, provider-aware (any address)

**Provider detection** (from the mail-server names only; `matrix::test_provider_is_detected_and_a_healthy_setup_is_all_good`, 8 services):

| Service | Recognised by mail servers ending in | Its SPF name | Signing labels tried | Checked on real DNS |
|---|---|---|---|---|
| Google Workspace (Gmail) | `google.com`, `googlemail.com` | `_spf.google.com` | `google` | yes (google.com) |
| Microsoft 365 (Outlook) | `protection.outlook.com`, `mx.microsoft` | `spf.protection.outlook.com` (or `secureserver.net` when bought through GoDaddy) | `selector1`, `selector2` | yes (microsoft.com) |
| Zoho Mail | `zoho.com`, `zohomail.com` | `zoho.com`, `zohomail.com` and names under them | `zmail`, `zoho` | yes (zoho.com) |
| Zoho Mail (India) | `zoho.in`, `zohomail.in` | `zoho.in`, `zohomail.in` and names under them | `zmail`, `zoho` | yes (zoho.in) |
| GoDaddy Professional Email | `secureserver.net` | `secureserver.net` | (ours: `titan1`, `mail`) | yes (launchwitness.com) |
| Titan Email | `titan.email` | `spf.titan.email` | `titan1` | yes (titan.email) |
| Hostinger Email | `hostinger.com`, `hostinger.in` | `_spf.mail.hostinger.com` | `hostingermail-a/b/c` | **no**: from memory of Hostinger's docs |
| Cloudflare Email Routing | `mx.cloudflare.net` | `_spf.mx.cloudflare.net` | `cf2024-1` | **no**: from memory of Cloudflare's docs |
| Null MX (`0 .`) | — | — | none (not applicable) | yes (example.com) |
| No MX | — | — | none (not applicable) | yes (neverssl.com) |
| Unknown provider | anything else | **no values are ever given** | none (we don't guess) | yes (jvns.ca) |
| Two services mixed | — | no values given | none | offline only |

| Scenario | What we show | Sure | Shown | Doctor | Test (`matrix::`) |
|---|---|---|---|---|---|
| Healthy, known service | Emails to this address have somewhere to go: *Service*. | seen | ✓ | none | `test_provider_is_detected…` |
| Healthy, unknown service | …somewhere to go (an email service we don't recognise). | seen | ✓ | none | `test_null_mx_no_mx_unknown_and_mixed` |
| Null MX | This address says it doesn't accept email. | seen | ✕ | explain (deliberate setting) | same |
| No MX | This address has no mail servers listed, so emails sent to it will almost certainly not arrive. | not seen | ✕ | explain | same |
| Two services mixed | Emails to this address are split between two different email services (A and B)… | seen | – | explain, no values | same |
| MX is an alias (CNAME) | Its mail server name is an alias for another name. The rules for email don't allow that… | seen | – | explain | `test_mx_alias_ip_literal_and_one_dead_server` |
| MX is an IP literal | Its mail server is listed as a bare number instead of a name, which mail services refuse. | seen | ✕ | explain | same |
| All MX hosts don't resolve | Its mail servers are listed by names that don't exist, so emails to it can't be delivered. | seen | ✕ | explain, that service's servers | `test_mail_servers_that_do_not_exist` × 8 |
| One MX host doesn't resolve | One of its mail servers is listed by a name that doesn't exist. Emails still have another way in. | seen | – | explain | `test_mx_alias…` |
| SPF missing | It doesn't say which servers may send its email, so its emails may land in spam. | not seen | ✕ | explain, that service's line | `test_each_problem_on_each_provider` × 8 |
| More than one SPF record | It has more than one sending-permission line. Mail services treat that as an error… | seen | ✕ | explain | same × 8 |
| SPF `+all` | …allows every server in the world to send as this address, so it protects nothing. | seen | ✕ | explain | same × 8 |
| SPF `?all` | …takes no position on other servers, so it protects nothing. | seen | ✕ | explain | same × 8 |
| SPF syntax error | Its sending-permission line has a mistake in it, so mail services can't read it. | seen | ✕ | explain | same × 8 |
| SPF over 10 lookups (nested) | …look up too many other names (N; the limit is 10)… | seen | ✕ | explain | `test_spf_lookup_limit_counts_nested_includes` |
| SPF over 2 empty lookups | …refers to N names that don't exist (the limit is 2)… | seen | ✕ | explain | `test_spf_loops_dead_includes_voids…` |
| SPF include loop / too deep | …refers back to itself in a circle… / …nested too deeply… | seen | ✕ | explain | same |
| SPF includes a name with no SPF | …refers to another name that has no working sending-permission line of its own… | seen | ✕ | explain | same |
| SPF doesn't name the detected service | It has a sending-permission line, but we didn't see *Service* named in it. If this address sends email through *Service*… | not seen | – | explain | `test_spf_that_does_not_name…` × 8 |
| SPF with no `all` | …doesn't say what to do with other servers, so it protects very little. | seen | – | explain | `test_spf_question_cap_macros…` |
| SPF `~all` / `-all` | …tells mail services to treat all others as suspicious / to refuse all others. | seen | ✓ | none | same |
| SPF with a macro, or an include we couldn't follow | …we couldn't follow everything it refers to just now… | couldn't check | – | none | same, `test_a_lookup_that_fails_on_our_side…` |
| SPF split over several strings | read as one line | — | — | — | same |
| DMARC missing | It isn't protected against fake emails in its name. | not seen | ✕ | explain | `test_each_problem_on_each_provider` × 8 |
| More than one DMARC record | It has more than one fake-email protection line, so mail services ignore them all. | seen | ✕ | explain | same × 8 |
| DMARC syntax | Its fake-email protection line has a mistake in it, so mail services ignore it. | seen | ✕ | explain | same × 8 |
| DMARC `p=none` | It only watches for fake emails in its name (monitoring only): fake mail in its name still gets through. | seen | – | explain | same × 8 |
| DMARC quarantine / reject | It is protected against fake emails in its name: they are sent to spam / refused. | seen | ✓ | none | `test_dmarc_reject_reports_parent…` |
| DMARC reports address | adds "Reports about it are sent to an address its owner chose." | seen | (info) | none | same |
| DMARC on the parent name (`sp=`) | "(the rule is set on its parent name)" | seen | as policy | — | same |
| DKIM key found | Its emails can be signed: we found a signing key. | seen | ✓ | none | `test_provider_is_detected…` |
| DKIM not found under known labels | **We couldn't check** whether its emails are signed: a signing key can only be looked up by its private label… *(never "missing")* | couldn't check | – | explain, that service's steps | `test_dkim_is_never_called_missing` × 8 |
| DKIM key withdrawn (`p=` empty) | It has a signing key for its emails, but the key has been switched off (withdrawn). | seen | – | explain | `test_dkim_withdrawn_half_set_up_and_wildcards` |
| DKIM alias with no key behind it | Signing is set up for its emails, but the key it points to isn't published… | not seen | – | explain | same |
| Wildcard answers for any label | We couldn't check… | couldn't check | – | explain | same |
| No email on this address | This address isn't set up for email, so there is no email signing to check. | seen | – | none | `test_null_mx_no_mx_unknown_and_mixed` |
| **Our** lookup failed (any of MX / SPF / DMARC) | We couldn't read this just now (the problem was on our side, not theirs)… | couldn't check | – | none | `test_a_lookup_that_fails_on_our_side…` × 3 |
| A shop on a subdomain | judged by its domain's email (an alias is not a domain) | — | — | — | `test_a_shop_on_a_subdomain…` |

Advice never names another service's settings: `test_each_problem_on_each_provider` asserts it for all 8 services × 9 problems, and an unknown
service gets the sentence "We don't recognise the email service this address uses, so we won't guess its settings…" and no values.

## 3. Our own shops: the Doctor

| Scenario | What happens | Test |
|---|---|---|
| The seller's email is on another service (Google, Microsoft, Zoho, Zoho India, Titan, Hostinger, Cloudflare, unknown) and an email check fails | **Needs you**, written by code (the model isn't asked): "Email for your address is now handled by *Service*… we never change another email service's settings", plus that service's own steps. Nothing is written. | `providers::test_another_services_mail_is_explained_never_fixed_or_overwritten` (8 services × 2 checks) |
| The same, and a fix is asked for directly | The guarded write refuses; the zone is unchanged. | same |
| Our own mail servers went missing | **Fix** (`readd_mx`), re-checked. | `providers::test_our_own_missing_settings_are_still_fixed` |
| Her SPF line names us and another sender; she added a record after launch | Both are kept. | `providers::test_a_shared_spf_line_and_later_records_are_kept` |
| Mail sign-in refused | The instruction is the code's (`MAIL_SIGN_IN_REFUSED`), never the model's. | `test_s11_doctor.py` |

## 4. Real-network run (2026-11-16, from the owner's laptop)

Read-only: public DNS questions and one home-page visit each. How to run: `cd backend && ../.venv/Scripts/python -m pytest -m network tests/test_s11b_network.py -q`
(add `LW_SAVE_FIXTURES=1` to re-save `tests/fixtures/network/*.json`; email addresses in the saved answers are replaced). The saved answers are
replayed offline by `matrix::test_saved_real_answers_still_give_the_same_findings` (17 files).

| Domain | What we showed |
|---|---|
| google.com | Google Workspace · SPF good (`~all`) · signing: couldn't check (label unknown) · fake-email protection: refused |
| microsoft.com | Microsoft 365 · SPF good (`-all`, 6 lookups) · signing key found (`selector2`) · refused |
| zoho.com / zoho.in | Zoho Mail / Zoho Mail (India) · SPF good · signing: couldn't check · refused |
| launchwitness.com | GoDaddy Professional Email · SPF good (`-all`) · signing: couldn't check · sent to spam |
| titan.email | Titan Email · SPF good (7 lookups) · signing key found (`titan1`) · refused |
| example.com (mail) | says it doesn't accept email · SPF good (`-all`) · no signing to check · refused |
| neverssl.com (mail) | no mail servers · SPF missing · no signing to check · protection missing |
| jvns.ca | an email service we don't recognise · SPF `?all` (protects nothing) · couldn't check · sent to spam; steps give no values |
| expired.badssl.com | certificate expired |
| wrong.host.badssl.com | certificate belongs to a different name |
| self-signed.badssl.com | certificate made by the site itself |
| untrusted-root.badssl.com | certificate from an authority browsers don't trust |
| http.badssl.com | the secure address sends visitors back to plain http |
| neverssl.com (web) | answers only on plain http, with no padlock |
| github.com | answered securely (200) · certificate good · http → https · HSTS |
| example.com (web) | answered securely (200) · certificate good · also answers on plain http with no redirect (a note) |

Not found: a domain on Cloudflare Email Routing or Hostinger Email that I could identify from public DNS alone, so those two rows are proven
offline only.

**Bugs the real run found (each got a failing offline test first, then the fix):**
1. Zoho's own SPF names (`spf.zoho.com`, `spf.zohomail.com`) weren't recognised as Zoho → "didn't see Zoho named". Names under a service's name now count.
2. example.com answers for *any* signing label (a wildcard), so we said "it has a signing key, switched off". Now: a wildcard → couldn't check; a domain with no email → "no signing to check"; an unknown service → no labels tried.
3. A blog subdomain that is an alias was judged as its own email domain. An alias is no longer treated as a domain.
4. example.com: the page opened, yet we said "certificate not trusted", because the handshake used the system's trust list and the fetch used another. Both now use the same list, and a page that opened is never called a certificate failure.
5. expired.badssl.com came out as "untrusted" for the same reason; now "expired".
6. http.badssl.com (https redirects to http) came out as a vague "page we don't open". Now its own finding.
7. Old test fixtures had a mail server with no address and an SPF line referring to a name with no SPF; both are now (correctly) reported, so the fixtures were made genuinely healthy.

**Watch job on real addresses** (`network::test_watch_job_on_real_addresses_is_read_only_and_does_not_repeat`): example.com, expired.badssl.com,
github.com. First run: one alert email, to the watcher only; second run: none. Nothing is sent to the watched domains.

## 5. Our own shops: every check has a failure path (S11b Part 2)

No check ends in a silent "unknown" or a generic error. `gaps::test_every_failed_check_ends_in_a_fix_or_exact_steps_even_with_claude_down`
forces each of the 8 checks to fail in both launch kinds with Claude switched off, and requires an applied fix or a "needs you" with plain
steps written by code (stored on the check's row, so the report shows it).

| Check | When it fails | Doctor | If Claude is down |
|---|---|---|---|
| Address leads to the shop (`site_points`) | investigator → `repoint_site` (own-domain: `restore_backup` only with the owner's OK) | fix | the one standard fix runs |
| Padlock + the shop's own page (`https`, marker) | investigator → `retry_certificate` / `repoint_site`; a parked page fails the marker | fix, else needs you | needs you, exact steps |
| Mail servers / sending permission / signing / fake-email protection, shop under our domain | never written by code (they are our mailbox's settings) | needs you: "This one is on our side… our team looks after" | same text (code) |
| The same four, on the seller's own domain | `readd_mx` / `readd_email_auth`; another service's mail → explain only (section 3) | fix, else needs you | the one standard fix runs (`gaps::test_with_claude_down_the_standard_fix_still_runs`) |
| Test order: order form | "We couldn't open your order form…" | needs you, exact steps | same |
| Test order: mail server refused | investigator → `MAIL_SIGN_IN_REFUSED` (code's words) | needs you | same |
| Test order: inbox | "sent but hasn't arrived" / waiting for "Yes, I got it" | needs you | same |
| Settings unchanged (`settings_match`) | alert only: "If you changed them on purpose, nothing needs doing…" | needs you | same |
| Renewals (domain, certificate, team mailbox) | one email per threshold; the team card | needs you (renewing costs money: never done by code) | not involved |
| Watch-address | one email per new problem, explain only | explain | not involved |

| Situation | What happens | Test (`gaps::`) |
|---|---|---|
| **Our** DNS lookup fails during a shop check | "We couldn't look this up just now. The problem is on our side, not yours…": not passed, no fix, no re-check as a failure, no alert, an open alert is not cleared | `test_our_dns_failure_is_couldnt_check_with_no_fix_and_no_alert`, `test_authoritative_resolver_tells_no_answer_from_our_failure` |
| A shop uses up its time budget (quick 90 s, daily 300 s) | the remaining checks are saved as "This check couldn't finish in time, so we don't know yet": never passed | `test_a_slow_shop_is_recorded_as_couldnt_finish_never_as_passed`, `test_monitor_gives_each_shop_a_time_budget` |
| One shop's check blows up | recorded as "couldn't finish" in the audit log; the round carries on with the next shop | `test_one_broken_shop_does_not_stop_the_others` |
| Every outside call has a timeout | SMTP, IMAP, GoDaddy, Claude, DNS, page fetch | `test_every_outside_call_has_a_timeout` |
| A check is fixed 3 times in a day and breaks again | no 4th automatic fix; "needs you" with "This keeps breaking…"; ONE email "Something keeps breaking on …" | `test_a_check_that_keeps_breaking_stops_being_fixed_and_emails_once` |
| Fail → alert → fine → fail again, repeatedly | 1st: the normal email; 2nd: one "keeps breaking" email; then silence for the day | `test_fail_alert_recover_fail_again_sends_one_keeps_breaking_email_then_goes_quiet` |
| Our mail service is down when an alert is due | recorded as not sent, tried again on the next round, shown to the team on `/api/health` (`alerts_unsent`) | `test_alert_that_could_not_be_sent_is_recorded_retried_and_shown_to_the_team`, `test_watch_alert_that_could_not_be_sent_is_retried` |
| The checker's own HTTPS look meets a redirect to another host, plain http or a private address | refused; one request, to the shop only | `test_https_probe_never_follows_a_redirect_off_the_shop` (5 targets) |
| A practice shop is monitored | only ever against the pretend world; all its proof is labelled practice | `test_practice_shops_are_never_checked_against_real_services` |
| A shop the team paused | its shared proof page answers 404 | `test_a_paused_shop_has_no_public_proof_page` |
| **Public resolvers (S13b), daily run only** | each live shop's address is also asked of Google 8.8.8.8, Cloudflare 1.1.1.1 and Quad9 9.9.9.9; saved through `proof.add` as a `site_points` / `public_resolvers` hop: "Reachable from 3 of 3 public resolvers" (report: monitoring card "Seen from the wider internet"). Quick rounds don't ask | `test_s13b_public_resolvers::test_daily_run_saves_it_through_the_proof_chain`, `…test_quick_rounds_do_not_ask` |
| One (or more) public resolvers disagree or don't answer | said plainly ("Quad9 still shows an old address", "has no address for it yet", "didn't answer us": "this usually clears by itself within hours; no alert for this"). **Never an alert, never a re-check, never fails the shop**: the shop's own nameservers stay the proof | `…test_one_resolver_disagreeing_never_alerts_or_fails_the_shop`, `…test_one_disagrees_is_said_plainly` |
| The public look itself breaks | audit `public_resolvers` failed; the round carries on | `…test_a_broken_look_never_breaks_the_round` |

Whole-system invariants 9 (at most one "keeps breaking" email per check per day) and 10 (an unfinished check, and its run, are never
"passed") were added to `test_s11_invariants.py`.

## 6. Mystery shopper (S23b, daily, live non-guest shops)

Once a day, inside the shop's daily run and time budget (it needs `MYSTERY_RESERVE` = 100 s left of the 300 s), code looks at the
live page like a first-time customer on a phone (`app/agents/mystery.py`; plain HTTP + HTML, no browser) and compares what it reads
with what she saved (`live_contact.public_profile`: what customers are meant to see). It is saved as a `mystery_shopper` row in that
day's run (the report's "Mystery shopper" card, the incident timeline). **Only a finding confirmed by CODE can block orders, open an
incident or send an email.** Claude's findings are always "confusing". Nothing is ever fixed automatically.

| What code finds (key) | Severity | What the owner sees / does | Test (`test_s23b_mystery.py::`) |
|---|---|---|---|
| No order form (`no_order_form`) | blocks orders | "write to us" | `test_no_order_form_is_a_blocking_fact` |
| An item missing from the menu, a size missing, the basket's price ≠ hers, the menu's price ≠ hers (`missing_item:` `sizes_differ:` `price_mismatch:` `price_shown:`) | blocks orders | Review → check the item → Save | `test_code_finds_a_wrong_number_a_wrong_price_and_a_missing_item` |
| The WhatsApp / Call button opens another number (`whatsapp_differs`, `phone_differs`) | blocks orders | Review → check, confirm, Save | same |
| The date picker allows a day sooner than her notice, its days off differ, the PINs it checks differ, it offers a pickup/delivery she doesn't (`date_rule_differs`, `days_off_differ`, `pins_differ`, `fulfilment_differs`) | blocks orders | Review → check → Save | rules in `compare()`; no false alarm on any look × item/service/class: `test_page_reader_finds_nothing_wrong_on_a_consistent_page` (33 cases) |
| A realistic order (the earliest date she accepts, a place she serves) is refused by her own order rules (`valid_order_refused`) | blocks orders | the refusal's own words + "check dates, areas, item rules" | `parse_order_form` is run on it in `shop()` |
| The test order doesn't reach the thank-you page (`order_refused`); the pay step is missing (`pay_step_missing`); "pay now" without a UPI ID (`pay_link_missing`) | blocks orders | exact steps | `test_thank_you_page_must_show_the_pay_step` |
| The date picker starts later than her notice (`date_rule_later`); her hours aren't shown (`hours_missing`); an order that should be refused was accepted (`accepts:<rule>`) | confusing | report only | — |
| Claude (first-time customer view), cleaned: no link, email, domain, phone number or @handle it wrote survives; capped at 5 | always confusing | report only, never an email | `test_claude_findings_are_cleaned_and_never_block` |

| Situation | What happens | Test |
|---|---|---|
| The day's monitoring test order exists | re-opened with the same form token: the shop shows the same thank-you page, **no new order, no second email** | `test_daily_round_reuses_the_test_order_one_email_never_the_seller` |
| No monitoring test order in the last 26 h (the team's button) | one test order through the ticket path: TEST banner, LaunchWitness's check mailbox, `is_test`, never the seller | `test_own_run_places_one_test_order_to_the_check_mailbox` |
| Orders that must be refused (a closed day, sooner than her notice, a PIN outside her area) | posted as test orders (ticket): refused, nothing saved, nothing sent, no customer limit or abuse guard touched, audited `mystery_probe` "test: <rule>" | `test_orders_that_must_be_refused_create_nothing_and_count_against_no_limit` |
| She is taking a break | the page is read, no orders are tried | `test_a_shop_on_a_break_gets_no_test_orders` |
| The page doesn't open | "couldn't check" (unfinished): no incident, no email (the HTTPS check covers outages) | — |
| A blocking finding | an incident with exact numbered steps (Doctor-style, `needs_you`) + ONE email per finding key until a later visit no longer finds it | `test_staged_price_mismatch_blocks_orders_and_emails_once` |
| Prompt injection in her page text | page text is fenced as `<page_text>` data (angle brackets removed, so it can't close the fence); the reply is schema-bound, cleaned, capped | `test_page_text_is_fenced_data`, `test_claude_findings_are_cleaned_and_never_block` |
| Over `MYSTERY_SHOPPER_DAILY_USD` (default $0.50/day since S26, all shops), Claude down, bad JSON twice, no saved reply | code findings alone make the result; the blocked call is audited | `test_daily_cost_cap_blocks_the_call_code_findings_still_count`, `test_no_saved_reply_means_code_only`, `test_s26_mystery_full_page.py::test_ask_claude_uses_the_strong_model_and_its_own_cap_when_full` |
| Live Claude over the global cap | the sample (fixture) fallback is never used for a real shop | `test_a_sample_fallback_reply_is_never_used` |
| Guest, paused, not-live shops; `MYSTERY_SHOPPER_ENABLED=false`; under 100 s left in the budget | skipped (audited) | `test_guest_paused_and_unlaunched_shops_are_skipped`, `test_switched_off_and_out_of_time` |
| Staged fault `price_mismatch` (practice shops only) | the basket price of the first item is ₹50 more than the menu for one visit; a normal check run leaves it armed | `test_staged_price_mismatch_blocks_orders_and_emails_once`, `test_staged_fault_is_practice_only` |
| "Run mystery shopper now" | team only (`POST /api/admin/businesses/{id}/mystery`), its own check run, audited | `test_run_now_is_team_only` |

### S26: the whole live page (`MYSTERY_FULL_PAGE`, default on)

Code now reads the page's **visible text grouped by labelled section** (hero, info tiles, menu, order, how, about,
FAQ, get-in-touch, footer — found generically by the wrapper's `id`, so a Claude-designed S25 hero still groups
correctly) instead of one flat string, and crawls the page's own same-host links/assets. The one Claude call also
sees the whole page this way (strong model, `max_tokens` 600, own cap `MYSTERY_SHOPPER_DAILY_USD` raised to $0.50
to cover it) and is asked specifically for contradictions. Flag off = today's behaviour exactly: flat text capped
at `PAGE_TEXT_CHARS`, cheap model, no section/consistency checks, no crawl.

| What code finds (key) | Severity | What the owner sees / does | Test (`test_s26_mystery_full_page.py::`) |
|---|---|---|---|
| Hours text in any section reads as closed on different days than `days_off` (`hours_conflict`) | confusing | the exact days named, "check your hours and days off so they agree" | `test_pixelprints_exact_case_gives_hours_conflict`, `test_hours_agreeing_with_settings_gives_no_conflict` |
| "order N days ahead" differs from `min_notice_days` (`notice_text_differs`) | confusing | the section, the phrase, the number she set | `test_a_faq_notice_mismatch` |
| A shipping/delivery fee mention differs from `shipping_fee_inr`/`delivery_fee_inr` (`fee_text_differs`) | confusing | the section, the ₹ amounts on both sides | `test_a_fee_mismatch` |
| "sent within N days" differs from the dispatch setting (`dispatch_text_differs`) | confusing | the section, the phrase, the days she set | rules in `compare_full_page()` |
| A ₹ price outside the menu (e.g. the hero's "Prices start at ₹X") differs from the page's own cheapest non-addon item (`price_text_differs`) | **blocks orders** (same rule as `price_shown`) | the section, both amounts | `test_a_price_claim_outside_the_menu_that_disagrees_with_the_cheapest_item` |
| The same fact (notice/dispatch days) stated differently in two sections, neither disagreeing with her settings alone (`section_conflict`) | confusing | both sections, both phrases, "make your wording agree everywhere" | rules in `_settings_or_cross_section()` |
| Text that doesn't match a known pattern | no finding | — | `test_unparsable_text_is_never_a_false_alarm` |
| A same-host link, script, style or photo the page references answers 400+ (`broken_link:<path>`); an in-page `#anchor` with no matching `id` (`broken_anchor:<name>`) | confusing (blocks orders if the path mentions "order") | "something on your page is broken" | `test_a_broken_photo_is_found_by_the_crawl`, `test_a_broken_in_page_anchor_is_found` |
| More than `CRAWL_MAX_URLS` (25) links/assets on the page | only the first 25 are checked | — | `test_the_crawl_never_looks_at_more_than_the_cap` |
| A link to another host | never followed (same host-locked client as every other check) | — | `test_the_crawl_never_leaves_the_shops_own_host` |
| Every look × item/service/class, and an S25 designed hero, with consistent settings | zero findings | — | `test_a_fully_consistent_page_gives_zero_findings` (33 cases), `test_a_fully_consistent_s25_designed_hero_gives_zero_findings` |
| Injection inside a section's text | still fenced as one `<page_text>` block, angle brackets removed | — | `test_prompt_injection_in_a_section_cannot_break_the_page_text_fence` |
| Flag off | flat first-`PAGE_TEXT_CHARS` text, cheap model, no B/A checks | — | `test_flag_off_restores_the_narrow_cheap_tier_read` |

### S26 Fix 3: "Ask about your shop" (`ASK_ENABLED`, default on; `app/agents/ask.py`, `POST /api/businesses/{id}/ask`)

Replaces "Describe the problem" on the report. A preset chip maps straight to an area (no Claude call); free text
goes to ONE strong-model call (its own cap `ASK_DAILY_USD`, schema `{kind, areas, topic}`, `max_tokens` 300). Over
the cap, unavailable, or bad JSON twice: plain keyword rules (English + Hinglish) decide instead. A **question** is
answered at once, by code, from facts the app already has — no check run, no `SYMPTOMS_PER_DAY`. A **problem**
starts a check run scoped to what she meant (the Doctor still reads her words as data, exactly as before), and
shares the `SYMPTOMS_PER_DAY` quota with "Describe the problem". Flag off: the route is 404 and
`POST /describe-problem` behaves exactly as before.

| Area (from a chip, Claude, or keywords) | Checks run | Test (`test_s26_ask.py::`) |
|---|---|---|
| `site`, `security`, `wrong_page` (her address won't open / a security warning / opens someone else's page) | `site_points`, `https` only | `test_chip_maps_to_an_area_without_a_claude_call`, `test_security_and_wrong_page_chips_also_scope_to_address_and_padlock` |
| `emails` (order emails) | the four `email_*` checks + `test_order` | `test_emails_chip_scopes_to_mail_checks_and_a_test_order` |
| `menu_prices` (her menu/prices look wrong) | the mystery shopper's own page-reading code (`compare`/`compare_full_page`) only: **no Claude call, no new test order** (today's is reused the same way monitoring does) | `test_menu_prices_area_uses_mystery_code_checks_with_no_claude_call_and_no_new_order` |
| `unsure` (a problem, none of those fit) | every check, her words handed to the Doctor as data — identical to "Describe the problem" | `test_unsure_runs_every_check_like_describe_the_problem_did`, `test_a_problem_still_reaches_the_doctor_as_data_scoped_to_the_area` |

| Situation | What happens | Test |
|---|---|---|
| A question (`link`, `hours`, `ordering`, `payment`, `delivery`, `status`, `other`) | answered at once from saved facts (her shop link, `fulfilment`/`profile`, the last passing check); no run, no quota spent | `test_a_question_is_answered_at_once_with_no_check_run`, `test_every_topic_has_a_plain_code_answer` |
| Free text, fixture mode | the saved reply for the shop (same per-seller fixture convention as the Reader / mystery shopper) | `test_free_text_uses_the_saved_reply_in_fixture_mode` |
| Bad JSON twice / the model unavailable / over `ASK_DAILY_USD` / no saved reply | plain keyword rules (English + Hinglish) decide `kind`/`areas`/`topic` instead | `test_bad_json_twice_falls_back_to_keywords`, `test_claude_unavailable_falls_back_to_keywords`, `test_daily_cost_cap_blocks_the_call_and_falls_back_to_keywords`, `test_no_saved_reply_means_keyword_fallback` |
| A reply names a kind/area/topic outside our fixed list | the unknown value is dropped (an unknown `kind` reads as `"other"`, handled as a problem) | `test_a_reply_with_values_outside_our_fixed_list_is_filtered` |
| The same user/guest uses both routes | one shared daily quota (`SYMPTOMS_PER_DAY`) across `describe_problem` and `ask_problem` | `test_the_daily_quota_is_shared_with_describe_the_problem` |
| `ASK_ENABLED=false` | `/ask` is 404; `/describe-problem` is byte-for-byte unchanged | `test_ask_enabled_false_is_404_and_describe_problem_is_unchanged` |

Everything in this subsection is what runs with **`ASK_ASSISTANT_ENABLED=false`** since S27; `test_s26_ask.py`
sets that flag for its whole file, so it stays the proof that the old behaviour is intact.

### S27: the assistant answers the question itself (`ASK_ASSISTANT_ENABLED`, default on)

Claude now understands ANY question in its own words and WRITES the answer, instead of only sorting it into one of
six areas. It is given four blocks, all fenced as DATA with angle brackets removed (so nothing inside can close a
fence or become an instruction): `<help_sheet>` (plain sentences about how this app works, `app/agents/help_sheet.py`,
every line checked against the real code with its source beside it), `<her_shop>` (her saved public profile), `<status>`
(the latest result per check in IST, incidents, the mystery shopper's last visit, monitoring times, renewals) and
`<thread>` (her own last 3 turns from the last 30 minutes, read from the DB — the browser never sends them).

**Claude only reads and explains.** The only thing a reply can start is the same scoped check run S26 already ran;
it never changes the shop, DNS, settings or money, and `action` only picks which of ten fixed buttons to show —
code builds the link.

| What arrives from the model | What code does | Test (`test_s27_ask.py::`) |
|---|---|---|
| `reply` | stripped of every link, email address, phone number and @handle that isn't already one of HER saved values (her shop link, WhatsApp, phone, email) or this app's own address; markup and tags dropped, line breaks kept, cut at a sentence end | `test_a_foreign_link_or_number_is_stripped_and_her_own_is_kept` |
| a reply that is cleaned away to nothing | not claimed as an answer: `known` becomes false and she is offered the contact form | `test_a_reply_that_is_cleaned_away_entirely_is_not_claimed_as_an_answer` |
| `action` outside the ten fixed keys | dropped to `none` | `test_an_action_outside_our_fixed_list_becomes_none` |
| `areas` outside the six fixed keys | dropped; a problem with no area left checks everything | `test_an_area_outside_our_fixed_list_is_dropped` |
| `needs_checks` on one of our four chips | ignored: a chip IS a symptom description and code already knows its area exactly | `test_a_chip_always_runs_its_own_checks` |
| `known: false` | her reply (if any) plus the fixed line "I'm not sure about that one…" and the contact button | `test_off_topic_gets_the_models_one_line_and_no_run` |

| Situation | What happens | Test |
|---|---|---|
| A question that needs no checks | answered at once; no check run, no `SYMPTOMS_PER_DAY` spent | `test_a_question_is_answered_now_with_no_check_run` |
| A question that reports a problem | the S26 scoped run (above, unchanged), then a SECOND call writes the answer from its real results: what we checked, what we found, what we fixed, what she should do | `test_emails_question_runs_the_mail_checks_and_the_second_call_answers`, `test_the_doctors_exact_steps_reach_the_second_call` |
| The second call fails (cap, outage, bad JSON twice) | CODE writes the answer card from the results instead, in fixed wording (nothing wrong / we fixed it / needs you with exact steps) | `test_when_the_second_call_fails_code_writes_the_card` |
| The first call fails | "I can't answer questions right now" + the Report button; the four chips still run their checks and the code card answers | `test_claude_down_says_so_and_the_chips_still_run_their_checks`, `test_bad_json_twice_falls_back`, `test_the_daily_cost_cap_blocks_the_call_and_is_audited` |
| She is over `SYMPTOMS_PER_DAY` | never an error: the answer is written from the latest results we already have, plus a fixed line saying when she can run the checks again | `test_over_the_daily_check_budget_she_still_gets_an_answer` |
| Over `ASK_PER_DAY` (30 questions per user per day) | 429 with a plain sentence | `test_thirty_questions_a_day` |
| Prompt injection in her question, in her saved shop, or in an earlier turn | all four blocks are fenced with angle brackets removed, so no fence can be closed; the reply is schema-bound and cleaned | `test_injection_in_the_question_in_her_shop_and_in_a_turn_is_fenced_as_data`, `test_angle_brackets_in_her_saved_shop_cannot_close_a_fence` |
| Her words and our answers | stored as `AskTurn` rows, owner-only, NEVER in the audit log (only their length, as in S12), purged after 7 days and with the shop | `test_her_words_are_never_in_the_audit_log`, `test_another_owner_never_sees_her_thread`, `test_questions_are_purged_after_seven_days`, `test_deleting_the_shop_takes_her_questions_with_it` |
| Both calls' cost | one shared cap `ASK_DAILY_USD` (default $1.00; both fixtures keep the `ask_` prefix the cap query counts), strong model, `max_tokens` 500, one retry on bad JSON | `test_the_daily_cost_cap_blocks_the_call_and_is_audited` |
| The help sheet | every `#/` page it names is a real route of the frontend router | `test_every_help_sheet_route_exists` |
| `ASK_ASSISTANT_ENABLED=false` | S26 Fix 3 exactly: the old shapes, the old box, no thread | `test_the_flag_off_is_s26_exactly` + all of `test_s26_ask.py` |

The answers themselves are judged by a person, not by a test: `scripts/ask_eval.py` asks 28 real questions
(English, Hindi and Hinglish) against a scratch shop and prints each answer, its action and whether it claimed
to know. `--dry-run` prints the prompts and the worst-case cost (about $0.33) and needs no key.

## 7. "Designed for you by Claude" (S23b): what code checks before a custom design is shown or drawn

Claude returns a design spec (strict JSON), never HTML or CSS (`app/agents/design_custom.py`). Code checks every value
(`app/sites/design_spec.py`) when it arrives, when it is stored on the profile, and every time the page is drawn. The page gets
it only as CSS custom properties and fixed class names; the menu layout, her words, the order form and the basket are the same
markup as before.

| What arrives | What code does | Test (`test_s23b_design.py::`) |
|---|---|---|
| A colour that isn't `#rrggbb` (`red`, `#12`, `url(...)`, `#fff;}body{`) | the whole spec is refused (`#abc` is read as `#aabbcc`) | `test_a_colour_must_be_a_hex_colour`, `test_short_hex_and_capitals_are_accepted_as_the_same_colour` |
| A pair the page uses below WCAG AA 4.5:1 (text / muted / accent on background and surface; button text on the accent) | the colour's lightness is nudged (same hue) until it passes; if it can't, refused | `test_a_hard_to_read_colour_is_nudged_until_it_passes`, `test_any_palette_is_either_refused_or_passes_everywhere` (400 random palettes, derived tints too) |
| A light background with a dark surface (or the reverse); a template's own colours | refused | `test_light_background_with_a_dark_surface_is_refused`, `test_a_templates_own_colours_are_refused` |
| A font, hero, card style, radius, spacing, drawing or arrangement not on its list; a headline-only font (no ₹) as body font | refused | `test_every_key_must_be_on_its_list`, `test_headline_only_fonts_never_set_prices_or_body_text` |
| Headlines with links, numbers, claims or words she never used; a reason with a link | dropped / replaced by a plain sentence | `test_headlines_and_reason_are_held_to_her_words` |
| Prompt injection in her own words | fenced as `<her_words>` data (angle brackets removed) | `test_prompt_fences_her_words_as_data_and_asks_for_no_markup` |
| A refused spec twice, bad JSON twice, no saved reply, Claude resting, over `DESIGNER_DAILY_USD` | "We couldn't make a design just for you this time, so we suggested one of our standard designs instead." + the rule-based standard design; nothing saved; audited `design_custom_made` fallback | `test_hostile_reply_is_refused_and_a_standard_design_is_used`, `test_daily_cost_cap_stops_the_call_before_it_is_made`, `test_claude_resting_never_serves_a_saved_sample_reply`, `test_a_failed_version_says_so_plainly_and_saves_nothing` |
| A stored spec that no longer passes (edited database, older rules) | never shown, never drawn, can't be applied | `test_a_stored_spec_is_checked_again_on_load`, `test_a_stored_card_that_no_longer_passes_is_never_shown` |
| The Review form sends a `custom_design` | ignored: only the design routes set it | `test_the_review_form_can_neither_set_nor_drop_it` |
| More than 3 versions a day for one shop (`CUSTOM_DESIGNS_PER_DAY`) | 429 with plain words | `test_three_versions_a_day` |
| The mystery shopper on any custom page (every hero x three sellers) | no false alarm | `test_the_mystery_shopper_reads_every_custom_page_without_false_alarms` |


## 8. "Design a whole new page for me" (S25): what code checks before a page designed by Claude is shown or drawn

Behind `SITE_DESIGNER_ENABLED` (default false; off = the standard page, byte for byte). Claude (the strong model, own cap
`DESIGNER_SITE_DAILY_USD`) returns `html_layout` + `css` + `palette` + `fonts` + `menu` + `reason`
(`app/agents/design_site.py`). It only places our eleven slots; code renders every slot, the one order form, the basket,
the links, the marker and the footer (`app/sites/site_design.py`, `app/sites/site_check.py`, rules in `docs/S25.md`).
Checked when it arrives, when it is used, when the stored card is loaded, and every time the page is drawn.

| What arrives | What code does | Test |
|---|---|---|
| A tag, attribute, class, text, comment or entity outside the allowlist; too many elements, too deep, too long | the whole design is refused; the page is rebuilt from the parsed tree, never echoed | `test_s25_site_design.py::test_html_outside_the_allowlist_is_refused`, `::test_size_limits`, `::test_the_page_is_rebuilt_from_the_tree_never_echoed` |
| A slot missing, repeated or nested | refused (never fixed up) | `::test_every_slot_exactly_once` |
| CSS outside the grammar (`position`, `display:none`, `opacity`, `height`, negative margins, literal colours, `url(`, `@import`, `!important`, ids, attribute selectors, `form`/`input`/`.hp`/`.btn-wa`) | refused; every selector written out again under `.lw-site` | `::test_css_outside_the_allowlist_is_refused`, `::test_css_limits`, `::test_css_is_case_insensitive_but_written_out_lower_case`, `::test_decorations_are_only_elements_without_a_slot_inside` |
| `var()` naming anything the page doesn't define (`--evil`, `--text`), with a fallback (`var(--bg, url(...))`), nested, escaped, or a token where its property doesn't allow it; redefining a token (`--bg: red`) | refused | `test_s25_site_design.py::test_unsafe_css_is_still_refused` |
| An accent / art colour or gradient behind a slot | refused, with words that say it belongs on a slot-free decoration | `::test_unsafe_css_is_still_refused`, `::test_a_refused_reason_says_how_to_fix_it` |
| Grid tracks whose narrowest widths don't fit the screen (`360px` alone, `minmax(300px, 1fr)` x2 at 760px, `calc()`, negative) | refused; decimal `fr`, `minmax(0, 1.2fr)`, plain lengths that fit are allowed | `::test_real_model_css_that_is_safe_is_allowed`, `::test_unsafe_css_is_still_refused` |
| A palette below AA, a font not on its list, a body font without ₹, an unknown menu | nudged or refused (same rules as S23b); every text token passes on every background token | `::test_palette_fonts_and_menu_are_checked`, `::test_any_palette_is_either_refused_or_every_text_token_passes_on_every_background_token` |
| A hostile reply (`fixtures/claude/designer_site_injection.json`: `<script>`, links, an overlay, a hidden order slot, a second form and menu, free text, `@import`, a link in the reason) | refused with plain words; standard design offered | `::test_the_injection_fixture_is_refused`, `test_s25_design_site_agent.py::test_a_hostile_reply_is_refused_with_plain_words` |
| The page as drawn: a slot not exactly once, outside the one form, the marker missing, a mystery-shopper finding her current look doesn't have | refused before she sees it; at render time the standard look is drawn (warning logged) | `test_s25_site_render.py::test_a_designed_page_has_every_slot_once_inside_one_form_and_passes_every_check`, `::test_services_and_classes_pass_too`, `::test_a_page_that_fails_its_checks_when_drawn_gets_the_standard_look`, `::test_problems_finds_each_broken_rule` |
| Her words inside slots | escaped data, as on every page | `test_s25_site_render.py::test_her_words_stay_escaped_data_in_the_slots`, `test_s25_design_site_agent.py::test_her_words_are_fenced_data_and_her_contacts_and_prices_are_never_sent` |
| A stored card or design that no longer passes (edited DB, older rules, her shop changed) | never shown, drawn or used | `test_s25_site_routes.py::test_a_stored_card_that_no_longer_passes_is_never_shown_or_used`, `::test_use_checks_everything_again`, `test_s25_site_render.py::test_a_stored_design_that_no_longer_passes_is_dropped_on_load_and_never_drawn` |
| No saved reply (a real shop in fixture mode), Claude resting, over `DESIGNER_SITE_DAILY_USD` | no call / no sample design; "We couldn't make a whole new page…", colours-and-fonts design instead | `test_s25_design_site_agent.py::test_a_shop_without_a_saved_reply_gets_no_design_never_another_shops`, `::test_its_own_daily_cap_stops_the_call_before_it_is_made`, `::test_a_resting_live_client_never_serves_a_sample_design`, `test_s25_site_routes.py::test_a_refused_page_says_so_plainly_and_offers_the_colours_design` |
| More than 3 presses a day (`SITE_DESIGNS_PER_DAY`, failed ones count) | 429 with plain words | `test_s25_site_routes.py::test_three_presses_a_day_failed_ones_too` |
| The Review form sends a `site_design` | ignored: only the design routes set it | `test_s25_site_routes.py::test_the_review_form_can_neither_set_nor_drop_it` |
| Flag off (or switched off later) | routes 404, nothing offered, her template drawn | `test_s25_site_routes.py::test_flag_off_the_routes_do_not_exist_and_nothing_is_offered`, `::test_flag_switched_off_later_draws_her_template_again`, `test_s25_site_render.py::test_flag_off_draws_exactly_the_standard_page` |
| Several things wrong at once (live run 2 showed one per paid call) | every problem listed: HTML, selector, property, value, palette, fonts, menu, each with the selector, @media and what is allowed there; `--recheck` prints them one per line | `test_s25_real_css.py::test_every_problem_is_reported_in_one_go`, `::test_each_problem_names_the_selector_the_property_and_the_value`, `test_s25_capture.py::test_recheck_prints_every_problem_one_per_line` |
| Ordinary layout CSS (cursor, `max-width: 1200px`, a 12px decoration, calc/min/max/clamp, flex/grid on hooks, transitions, hover states, media queries) | allowed within bounds per what the selector styles | `test_s25_real_css.py::test_ordinary_layout_and_typography_css_passes`, `::test_what_the_live_replies_wrote_passes_when_it_is_safe`, `::test_a_big_realistic_page_passes_every_check`, `::test_the_big_page_passes_the_page_checks_as_drawn` |
| Anything that hides, squashes, covers or moves a slot (fixed heights, `display:none`, opacity, z-index, position, transform, narrow or too-wide widths, overflow) | refused with its reason; every slot sits on layer 6, nothing a design writes can reach it | `test_s25_real_css.py::test_unsafe_css_is_refused_with_its_reason`, `::test_every_slot_sits_on_a_layer_no_design_can_reach`, `::test_a_decoration_or_photo_never_gets_wider_than_the_screen` |
| Injection through `var()`, `calc()`, attribute selectors, `image-set`, `data:`, `-moz-binding`, @-rules | refused | `test_s25_real_css.py::test_injection_attempts_are_refused` |
| A design's colour rule that would beat a button's or badge's accent pair on specificity | the pairs are pinned with `!important` (a design can't write `!`) | `test_s25_real_css.py::test_code_drawn_colour_pairs_win_over_any_design`, e2e `w-s25` contrast check |
| The prompt and the checker drifting apart | the prompt's rules are written from the checker's table; a test compares them | `test_s25_real_css.py::test_the_prompt_lists_every_allowed_property_and_every_refused_one` |
| "The designed page was not drawn" | says why: flag off, allowlist problems (all of them), render error, no main area | `test_s25_site_render.py::test_a_page_that_is_not_drawn_says_why`, `::test_flag_off_check_fails` |
| In a real browser at 390 and 1440 (meera_cakes, tailor, tiffin_service) | every slot with content has a box and is shown; one form; no sideways scroll; no console errors; every visible word ≥ 4.5:1 against what's behind it; the basket total adds up | `e2e/tests/w-s25.spec.ts` |
