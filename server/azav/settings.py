"""Settings for the AZAVClub apps' backend.

Everything secret or site-specific comes from the environment. On the server
that is /etc/azavclub/<site>.env, loaded by systemd; nothing secret is in git.
"""
from django.core.exceptions import ImproperlyConfigured
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
env = os.environ.get

DEBUG = env("DJANGO_DEBUG") == "1"
SECRET_KEY = env("DJANGO_SECRET_KEY") or ("dev-only-not-secret" if DEBUG else None)
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY is not set")

# The public address of the site, e.g. https://app.example.org. Used in emails,
# PayPal return addresses and as the expected WebAuthn origin.
SITE_URL = env("SITE_URL", "http://localhost:8000").rstrip("/")
# Each app has its own path (DESIGN.md D5): the public site at /, Members at
# /members/, SC at /sc/, the API at /api/.
MEMBERS_PATH = "/members/"
MEMBERS_URL = SITE_URL + MEMBERS_PATH
SITE_HOST = SITE_URL.split("://", 1)[1].split("/", 1)[0].split(":")[0]
ALLOWED_HOSTS = [SITE_HOST] + (["localhost", "127.0.0.1"] if DEBUG else [])
CSRF_TRUSTED_ORIGINS = [SITE_URL]

# WebAuthn relying party. Changing RP_ID later invalidates every passkey made
# under the old one, so production must decide it before anyone enrolls.
RP_ID = env("RP_ID", SITE_HOST)
RP_NAME = "AZAVClub"

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "club",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "azav.urls"
WSGI_APPLICATION = "azav.wsgi.application"
TEMPLATES = []

if env("DB_ENGINE", "mysql") == "sqlite":
    # IMMEDIATE: a transaction takes the write lock when it starts, so two requests writing at
    # once (two audit entries on one page load) wait their turn instead of "database is locked".
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": env("DB_NAME", str(BASE_DIR / "dev.sqlite3")),
                             "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 20}}}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": env("DB_NAME"),
            "USER": env("DB_USER"),
            "PASSWORD": env("DB_PASSWORD"),
            "HOST": env("DB_HOST", "localhost"),
            "OPTIONS": {"charset": "utf8mb4", "init_command": "SET sql_mode='STRICT_TRANS_TABLES'"},
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
TIME_ZONE = "America/Phoenix"
USE_TZ = True
LANGUAGE_CODE = "en-us"

# Sessions: members stay signed in on their own phone for a long time.
SESSION_ENGINE = "django.contrib.sessions.backends.db"
# A member stays signed in on a device until 244 days (about 8 months) pass without using the app; every use
# starts the count again (SESSION_SAVE_EVERY_REQUEST), so a snowbird's summer away doesn't sign them out (D1).
SESSION_COOKIE_AGE = 60 * 60 * 24 * 244
SESSION_SAVE_EVERY_REQUEST = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_NAME = "azav_session"
CSRF_COOKIE_NAME = "azav_csrf"
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False  # the pages read it to send X-CSRFToken
SECURE = SITE_URL.startswith("https://")
SESSION_COOKIE_SECURE = SECURE
CSRF_COOKIE_SECURE = SECURE
# HTTPS: uWSGI sets the request scheme from Nginx's HTTPS variable (uwsgi_params).
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

# Club rules. Dues come from config, never hard-coded in the pages.
DUES = env("DUES", "35.00")
GRACE_DAYS = int(env("GRACE_DAYS", "60"))
SOON_DAYS = int(env("SOON_DAYS", "60"))
# Renewing opens this many days before a member's renewal date. Earlier, the app shows no Renew
# button, so nobody pays a second year by mistake because they couldn't remember (owner, 2026-12-15).
RENEW_WINDOW_DAYS = int(env("RENEW_WINDOW_DAYS", "45"))
# Renewal reminder emails (club/reminders.py, DESIGN.md D11): this many days from a member's
# renewal date, negative before it. "off" stops them all, such as before production's first day.
REMINDER_DAYS = [int(d) for d in env("REMINDER_DAYS", "-30,-7,0,30").split(",") if d.strip()]
RENEWAL_REMINDERS = env("RENEWAL_REMINDERS", "on") != "off"
# How the public pages name the club's area when a member's city is too small to name.
CLUB_REGION = env("CLUB_REGION", "the West Valley")
# Drive times (DESIGN.md D13): our own routing engine, and how far counts as "near you".
OSRM_URL = env("OSRM_URL", "http://127.0.0.1:5000")
NEARBY_MINUTES = int(env("NEARBY_MINUTES", "30"))
# How addresses become map points (club/geo.py): nominatim (OpenStreetMap), census (the US
# Census Bureau, which refuses DigitalOcean servers) or off (tests).
GEOCODER = env("GEOCODER", "nominatim")

# Member portraits (DESIGN.md D27): members email their selfie to whoever holds this role.
PORTRAIT_ROLE = env("PORTRAIT_ROLE", "secretary")

# Uploaded files (newsletter PDFs). On a server: /srv/azavclub/SITE/media, which Nginx serves at
# /newsletters/ (ops/templates/nginx-https.conf).
MEDIA_ROOT = Path(env("MEDIA_ROOT", str(BASE_DIR / "media")))
# The public site (DESIGN.md D39): club/website.py builds its pages into MEDIA_ROOT/site/, which Nginx
# serves at /, and its uploaded files (review PDFs, covers, pictures) live in MEDIA_ROOT/files/,
# served at /files/. WWW_ROOT is where deploy.sh puts site.css and switch.js, so links to them carry
# their hashes. SITE_LIVE=1 only where the site is azavclub.com itself: no test-site banner, and
# search engines may list it.
WWW_ROOT = Path(env("WWW_ROOT", str(BASE_DIR.parent)))
SITE_LIVE = env("SITE_LIVE") == "1"
# The newsletter (DESIGN.md D16): sent on this day of the month at this hour, Arizona time. The
# editor is reminded on the REMIND days if nothing is uploaded yet; officers on the last of them.
NEWSLETTER_DAY = int(env("NEWSLETTER_DAY", "14"))
NEWSLETTER_HOUR = int(env("NEWSLETTER_HOUR", "9"))
NEWSLETTER_REMIND_DAYS = [int(d) for d in env("NEWSLETTER_REMIND_DAYS", "11,12").split(",") if d.strip()]
NEWSLETTER_MAX_MB = 20
# The first month ("2027-01") the editor and officers are reminded about a missing issue. Unset: no
# reminders, so a test or staging site never nags the real editor.
NEWSLETTER_START = env("NEWSLETTER_START", "")

# Sign-in
SELF_LINK_MINUTES = 30
OFFICER_LINK_DAYS = 7
CODE_ATTEMPTS = 5
EMAIL_REQUESTS_PER_15_MIN = 3   # per address
EMAIL_REQUESTS_PER_HOUR_IP = 120  # per IP address: everyone at a meeting shares its Wi-Fi's (Jan 27), so room for all
EMAIL_REQUESTS_PER_DAY = 10      # per address
CODE_FAILURES_PER_DAY = 15       # wrong codes per address, then codes pause for a day (links still work)
UNKNOWN_EMAILS_PER_DAY = 40      # "not on file" emails for the whole site, so it can't be used to spam strangers

# Mail: "outbox" keeps messages in the database for the SC app's test outbox;
# "gmail" sends through the Gmail API (see club/mail.py and tools/gmail_token.py).
MAIL_BACKEND = env("MAIL_BACKEND", "outbox")
MAIL_FROM = env("MAIL_FROM", "AZAVClub <noreply@example.com>")
# Where members write with questions (Renew's "Email the treasurer"). Defaults to the sending
# address unless that is a no-reply one.
_from_addr = MAIL_FROM.rsplit("<", 1)[-1].rstrip(">").strip()
CLUB_EMAIL = env("CLUB_EMAIL", "" if "noreply" in _from_addr or "no-reply" in _from_addr else _from_addr)
# The test site emails only these people (comma-separated), so a real member loaded there never
# gets a message from it. "name+anything@" matches "name@". Empty (production) sends to anyone.
MAIL_ONLY_TO = [a.strip().lower() for a in env("MAIL_ONLY_TO", "").split(",") if a.strip()]
# The test site may also email (owner, 2026-12-17, so testers can add their households): everyone whose
# record existed when this was set (records numbered up to MAIL_ALSO_RECORDS_UP_TO), and any household
# member a leader adds (MAIL_ALSO_HOUSEHOLDS=1). Never the newsletter or renewal reminders: those still
# reach only MAIL_ONLY_TO. Both are ignored where MAIL_ONLY_TO is empty, since that site emails everyone.
MAIL_ALSO_RECORDS_UP_TO = int(env("MAIL_ALSO_RECORDS_UP_TO", "0"))
MAIL_ALSO_HOUSEHOLDS = env("MAIL_ALSO_HOUSEHOLDS") == "1"
# One plain sentence about the next meeting for the Join page, such as "Our next meeting is the
# general meeting on Wednesday, January 27." Empty shows nothing. The Communications app will own this.
NEXT_MEETING = env("NEXT_MEETING", "")
# The club's weekly Zoom call (DESIGN.md D37), until the Communications app owns it. ZOOM_CHAT is
# when, as words for anyone, such as "Every Friday, 7:00 to 8:30 PM Arizona time". ZOOM_CHAT_URL is
# the meeting link with its password: private, so it lives only in the server's settings, and the
# app gives it only to welcomed members in good standing. Never put it in an email.
ZOOM_CHAT = env("ZOOM_CHAT", "")
ZOOM_CHAT_URL = env("ZOOM_CHAT_URL", "")
if ZOOM_CHAT_URL and not ZOOM_CHAT_URL.startswith("https://"):
    raise ImproperlyConfigured("ZOOM_CHAT_URL must start with https://")
GMAIL_CLIENT_ID = env("GMAIL_CLIENT_ID", "")
GMAIL_CLIENT_SECRET = env("GMAIL_CLIENT_SECRET", "")
GMAIL_REFRESH_TOKEN = env("GMAIL_REFRESH_TOKEN", "")

# PayPal: "sandbox" or "live" with credentials, or "pretend" for a labelled
# stand-in checkout page that records the payment without PayPal.
PAYPAL_MODE = env("PAYPAL_MODE", "pretend")
PAYPAL_CLIENT_ID = env("PAYPAL_CLIENT_ID", "")
PAYPAL_SECRET = env("PAYPAL_SECRET", "")
PAYPAL_PLAN_ID = env("PAYPAL_PLAN_ID", "")  # the yearly auto-renew plan, from manage.py paypal_plan (DESIGN.md D11)

# Proof-of-concept extras (sample data, test outbox, rule switches) are on
# only where this is set. Never on in production.
POC = env("POC") == "1"

# Who the nightly check (manage.py health_check) emails, besides whoever has the Site admin role.
# Comma-separated; empty is fine.
ALERT_EMAIL = env("ALERT_EMAIL", "")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
