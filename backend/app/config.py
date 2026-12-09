"""App settings, read from environment variables / `.env`.

Every field here must also appear in `.env.example` (a test checks this).
Defaults are the safe ones: sandbox GoDaddy, fixture Claude, purchases off.
"""

from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- App ---
    app_domain: str = "localhost"
    app_base_url: str = "http://localhost"
    # The app's own origin (scheme://host[:port]) for CSRF checks. Empty = taken from APP_BASE_URL.
    app_origin: str = ""
    # Emergency / command-line admin only (X-Admin-Token header). People sign in as admin with ADMIN_EMAIL.
    admin_token: SecretStr = SecretStr("change-me")
    # This address is the admin: created at startup, approved, role admin. Signs in by email link like everyone.
    admin_email: str = ""
    # LOCAL DEVELOPMENT ONLY. Uses plain-http cookie names/flags and shows the sign-in link on screen
    # instead of emailing it. The app refuses to start with this on an https APP_BASE_URL.
    dev_mode: bool = False
    # Accounts and limits
    session_days: int = 14
    signin_links_per_email_per_day: int = 5
    signin_links_per_ip_per_hour: int = 10
    max_shops_per_user: int = 3
    user_describes_per_day: int = 5  # each "describe" is one Claude call: this is the per-user daily Claude cap
    custom_designs_per_day: int = 3  # S23b: "Designed for you by Claude" versions per shop per day
    designer_daily_usd: float = 0.10  # S23b: Claude spend cap for custom designs per UTC day (all shops together)
    # S25: "Design a whole new page for me" (app/agents/design_site.py): off = the app is exactly as before S25
    site_designer_enabled: bool = False
    site_designs_per_day: int = 3  # versions per shop per UTC day (every press counts, failed ones too)
    designer_site_daily_usd: float = 1.00  # its own Claude cap per UTC day (all shops), under claude_daily_spend_cap_usd
    claude_site_max_tokens: int = 3000  # the strong model's reply: a layout + CSS
    design_suggestions_per_day: int = 10  # S23: "Design my shop" presses per shop per day (each is one cheap Claude call)
    # Every live shop needs its own HTTPS certificate, and the certificate authority allows about
    # 50 new ones a week per domain. This cap (and admin approval) keeps us under it.
    max_live_shops: int = 40
    shop_reports_per_visitor_per_day: int = 3
    # Public IP of the VPS; seller sites' A records point here.
    server_ip: str = "127.0.0.1"
    # true = GoDaddy, availability, mailbox, DNS checks and HTTP probes are in-memory
    # fakes (practice mode, nothing real changes). Set false on the VPS once the
    # real integrations are filled in (see PROGRESS.md "Real integration TODO").
    use_fakes: bool = True
    # How shop addresses exist in DNS. "per_shop": the app writes one A record per shop (the default).
    # "wildcard": the owner made `*.APP_DOMAIN -> SERVER_IP` by hand (GoDaddy's API refused our writes); the app
    # then writes and reads NOTHING at GoDaddy for shops, and still proves each one (nameservers + padlock + marker).
    dns_mode: Literal["per_shop", "wildcard"] = "per_shop"
    # Pretend world only: pause this many seconds before each launch step (0 = none). For demos, and for
    # the "kill the app mid-launch" check in deploy/README.md. Never affects real launches.
    practice_step_seconds: float = 0.0
    # Live-link guards (per visitor = per client IP, per UTC day; admin is exempt).
    visitor_describes_per_day: int = 5
    address_checks_per_hour: int = 10  # public "Check any address": per visitor
    address_checks_per_day: int = 500  # ... and for everyone together
    # The day hello@ (the app's one mailbox) lapses. Sign-in links, orders and alerts all go through it,
    # so /api/health and startup warn 14 days ahead. Empty = unknown.
    mailbox_expires_on: date | None = None
    visitor_launches_per_day: int = 3
    visitor_contacts_per_day: int = 5
    # Order form limits on every public shop (test orders from the checker don't count).
    orders_per_visitor_per_hour: int = 5
    orders_per_shop_per_day: int = 200
    # Light monitoring (APScheduler). Off in tests; the scheduler only starts with the app.
    monitor_enabled: bool = True
    # S26: after repoint_site/readd_mx/readd_email_auth, wait for every nameserver to show the new record before
    # re-checking it (GoDaddy's nameservers can disagree for 10-30s). false = today's behaviour: re-check at once.
    doctor_wait_dns: bool = True

    # --- Claude ---
    anthropic_api_key: SecretStr = SecretStr("")
    claude_mode: Literal["fixture", "live"] = "fixture"
    claude_model_strong: str = "claude-sonnet-5-5"
    claude_model_cheap: str = "claude-haiku-5-5"
    claude_max_tokens: int = 1500  # Namer, Doctor, policy (each asks for far less)
    claude_reader_max_tokens: int = 3000  # S21B: the Reader's long menus (each item has ~8 keys)
    claude_daily_spend_cap_usd: float = 3.0

    # --- GoDaddy ---
    godaddy_env: Literal["ote", "prod"] = "ote"
    godaddy_api_key: SecretStr = SecretStr("")
    godaddy_api_secret: SecretStr = SecretStr("")
    godaddy_ote_api_key: SecretStr = SecretStr("")
    godaddy_ote_api_secret: SecretStr = SecretStr("")

    # --- Spend guards ---
    allow_purchase: bool = False
    max_spend_usd: float = 15.0
    # Shown on the approval card only ("Email plan, bought separately on GoDaddy").
    # PLACEHOLDER: check against the real GoDaddy cart. Not covered by the spend guard.
    email_plan_estimate_usd: float = 23.88  # GoDaddy Professional Email Pro Light, 1-yr term ($1.99/mo); monthly term is $5.99/mo

    # --- Mail ---
    # Which email service the mailbox is on: decides the mail settings we expect to see (app/mail/providers.py).
    mail_provider: Literal["secureserver", "titan"] = "secureserver"
    smtp_host: str = "smtpout.secureserver.net"
    smtp_port: int = 465
    # ssl (465, default) | starttls (587) | plain: ONLY for a local catch-all on a one-word docker host
    # (e.g. `mailpit` in deploy/docker-compose.local.yml). Refused for any real host name.
    smtp_security: Literal["ssl", "starttls", "plain"] = "ssl"
    smtp_user: str = "hello@example.com"
    # S23b: the daily mystery shopper (app/agents/mystery.py): on/off, and its own Claude cap per UTC day (USD)
    mystery_shopper_enabled: bool = True
    # S26: MYSTERY_FULL_PAGE reads the whole page (strong model, own cap raised from the old cheap-tier $0.10 to
    # cover it) and compares every section with her settings and with each other; false = today's behaviour
    # (first PAGE_TEXT_CHARS of flat text, cheap model, no section/consistency checks, no link crawl).
    mystery_shopper_daily_usd: float = 0.50
    mystery_full_page: bool = True
    # S26: the "Run mystery shopper now" button polls and shows "Running…" until the result changes.
    # false = today's behaviour: "Starting…" while the POST is in flight, one reload 2.5s later, no polling.
    mystery_live_status: bool = True
    # S26 Fix 3: "Ask about your shop" (app/agents/ask.py), replacing "Describe the problem".
    # false = POST /api/businesses/{id}/ask answers 404 and /describe-problem is exactly as before.
    ask_enabled: bool = True
    # S27: "Ask about your shop" is a real Q&A assistant: Claude answers the question itself from her saved facts,
    # this app's help sheet and the thread, and when the question describes a problem a second call writes the
    # answer from the scoped run's results. false = exactly S26 Fix 3 (classify only; code writes every answer).
    ask_assistant_enabled: bool = True
    ask_per_day: int = 30  # questions per user (or guest workspace) per day; a check run still costs SYMPTOMS_PER_DAY
    ask_daily_usd: float = 1.00  # S27: covers BOTH assistant calls per UTC day (all shops together); S26 was $0.20
    monitor_workers: int = 4  # S13 B: shops checked at the same time by one process (each in its own thread)
    smtp_daily_limit: int = 450  # S13b: GoDaddy Professional Email allows 500/day per mailbox over SMTP; 50 kept for hand-sent mail
    smtp_password: SecretStr = SecretStr("")
    imap_host: str = "imap.secureserver.net"
    imap_port: int = 993
    imap_user: str = "hello@example.com"
    imap_password: SecretStr = SecretStr("")

    # --- Database ---
    database_url: str = "sqlite:///./data/launchwitness.db"


    @model_validator(mode="after")
    def _dev_mode_never_in_production(self):
        if self.dev_mode and self.app_base_url.lower().startswith("https://"):
            raise ValueError("DEV_MODE=true is for local http development only; remove it on an https server.")
        return self

    @model_validator(mode="after")
    def _plain_smtp_only_locally(self):
        host = self.smtp_host.strip().lower()
        if self.smtp_security == "plain" and ("." in host and host != "localhost"):
            raise ValueError("SMTP_SECURITY=plain is only for a local catch-all (a one-word host like `mailpit`).")
        return self

    @property
    def origin(self) -> str:
        """scheme://host[:port] of the app, used to check Origin / Referer on state-changing requests."""
        from urllib.parse import urlsplit

        u = urlsplit(self.app_origin or self.app_base_url)
        return f"{u.scheme}://{u.netloc}".lower()

    @property
    def session_cookie(self) -> str:
        return "lw_session" if self.dev_mode else "__Host-lw_session"

    @property
    def guest_cookie(self) -> str:
        return "lw_guest" if self.dev_mode else "__Host-lw_guest"


@lru_cache
def get_settings() -> Settings:
    return Settings()
