from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql://postgres:password@localhost:5432/myplacements"
    SECRET_KEY: str = "changethis"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 10080  # 7 days
    ANTHROPIC_API_KEY: str = ""
    # Rupees per US dollar, for the AI usage report only. The ledger stores what
    # Anthropic bills (USD); this converts it for display, so changing the rate
    # re-prices history consistently instead of mixing rates.
    AI_USD_INR: float = 88.0
    ENVIRONMENT: str = "development"
    # Apex domain that colleges live under as subdomains, e.g. rit.myjobcoach.in.
    # The leftmost label of the Host header is matched against College.code.
    BASE_DOMAIN: str = "myjobcoach.in"
    # Reserved subdomain for the platform console where super_admins sign in
    # (admin.myjobcoach.in). The apex itself is a public marketing site.
    ADMIN_SUBDOMAIN: str = "admin"
    # Where students with no college sign up and use the portal
    # (students.myjobcoach.in). Reserved: no college may take it as its code.
    STUDENT_SUBDOMAIN: str = "students"
    # Where employers' HR sign up and search students who chose to be found
    # (recruiters.myjobcoach.in). Reserved like the student host.
    RECRUITER_SUBDOMAIN: str = "recruiters"
    # Where uploaded files (e.g. student resumes) are stored, relative to the
    # backend working dir. Served read-only at /api/uploads.
    UPLOAD_DIR: str = "uploads"
    MAX_RESUME_MB: int = 5

    # --- Outbound email -----------------------------------------------------
    # Delivery goes through Resend's HTTP API (the same mechanism MyOBE uses),
    # so no SMTP connection is held open from a request handler. With no key
    # set, invites still work - the UI falls back to sharing the link by hand.
    RESEND_API_KEY: str = ""
    MAIL_FROM: str = "MyJobCoach <noreply@myjobcoach.in>"
    # Where replies land. The From address is a no-reply, but people do reply
    # to invites, so point them at a mailbox somebody actually reads.
    MAIL_REPLY_TO: str = ""
    # Mailbox the public contact form delivers to. Fixed here, never taken
    # from the request - the endpoint is open to anyone.
    SUPPORT_EMAIL: str = "help@myjobcoach.in"

    # --- Password-setup links -----------------------------------------------
    # How long a link stays valid. Students get a longer window because logins
    # are switched on in bulk, often well ahead of an orientation session.
    INVITE_EXPIRY_HOURS: int = 168  # 7 days
    STUDENT_INVITE_EXPIRY_HOURS: int = 720  # 30 days
    # Scheme for links we put in messages. http only for local development.
    LINK_SCHEME: str = "https"
    # Domain for links we put in messages, when it differs from BASE_DOMAIN -
    # locally "localhost:5173", so an emailed link opens the dev server
    # (rit.localhost:5173, students.localhost:5173) instead of production.
    # Empty means BASE_DOMAIN. Links only: tenant resolution never reads it.
    LINK_BASE_DOMAIN: str = ""

    # --- Daily updates ------------------------------------------------------
    # Timestamps are stored naive UTC throughout, but "today", the filing cutoff
    # and the digest window are all local questions for a college. See
    # app/core/timeutil.py.
    LOCAL_TIMEZONE: str = "Asia/Kolkata"
    # Shared secret for the unattended scheduler endpoint
    # (POST /api/daily-updates/cron/run). Blank disables the endpoint entirely.
    CRON_TOKEN: str = ""

    # --- GitHub (students' public repositories) -----------------------------
    # Optional. Without it GitHub allows 60 reads an hour from this server, shared
    # by every student. A fine-grained token with no permissions is enough.
    GITHUB_TOKEN: str = ""

    # --- Project ideas -------------------------------------------------------
    # The separate projects website, once it exists. Blank hides the link on
    # the portal's Project Ideas page.
    PROJECTS_SITE_URL: str = ""

    # --- Payments (Cashfree, the same account MyOBE uses) ---------------------
    # Students buy Premium or Gold here. With no keys set, checkout is off and
    # the portal says so; plans can still be granted from the console.
    CASHFREE_APP_ID: str = ""
    CASHFREE_SECRET_KEY: str = ""
    # TEST (sandbox) or PROD.
    CASHFREE_ENV: str = "TEST"
    # Webhooks are signed with the secret key; set this only if the dashboard
    # gives a separate webhook secret.
    CASHFREE_WEBHOOK_SECRET: str = ""

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()
