"""User-visible product identity.

The codebase is called ``shilex``. The product is currently presented to users
as "JARVIS". Every user-visible name comes from here so a rebrand only changes
this file (plus assets).
"""

from __future__ import annotations

from typing import Final

APP_DISPLAY_NAME: Final = "JARVIS"
ASSISTANT_NAME: Final = "JARVIS"
PUBLISHER: Final = "h4harshill"
# Where in-app feedback goes. Empty = no feedback address yet: the send_feedback tool
# isn't offered and "Report a problem" says so. Set it when the new address is ready.
FEEDBACK_EMAIL: Final = ""
# Offer "Sign in with Google"? Off until Google verifies the app (docs/GOOGLE_VERIFICATION.md):
# no Google cards, and features use their no-sign-in paths (email opens in the browser,
# the Mac Calendar...). Saved Google sign-ins stay in the keychain, unused, for later.
GOOGLE_SIGN_IN: Final = False

# Public pages (also entered on Google's OAuth Branding page). LICENSE_VERSION is
# the date of the terms users accept at first launch; bump it when they change.
WEBSITE_URL: Final = "https://h4harshill.github.io/jarvis/"
PRIVACY_URL: Final = WEBSITE_URL + "privacy.html"
TERMS_URL: Final = WEBSITE_URL + "terms.html"
LICENSE_VERSION: Final = "2026-10-13"
# Notify-only update check: latest version per channel, links only to these sites.
UPDATE_FEED_URL: Final = WEBSITE_URL + "version.json"
# Which AI model families suit which kind of job; refreshed daily (see other_ai/router.py).
MODEL_GUIDE_URL: Final = WEBSITE_URL + "models.json"
UPDATE_LINK_PREFIXES: Final = ("https://h4harshill.github.io/", "https://github.com/h4harshill/")
# Public half of the publisher's Ed25519 update-signing key (the private half is only in
# the publisher's Keychain; see scripts/update_signing_key.py). Updates are installed only
# when their release entry is signed by this key. Changing it orphans installed apps.
UPDATE_PUBLIC_KEY: Final = "aUDyuTvivd0C05Io0xQp1QjUm/zT+8CH3c2YcXVuIds="

# Stable identifiers. These must NOT change on rebrand: they name the user's
# data directories and keychain entries.
APP_ID: Final = "shilex"
APP_AUTHOR: Final = "Shilex"
BUNDLE_ID: Final = "app.shilex.desktop"
KEYRING_SERVICE: Final = "app.shilex.credentials"

# How the assistant is addressed by voice (while music plays, only speech that
# contains this counts). Covers common transcriptions: Latin, Devanagari, Gujarati,
# and the Korean/Japanese/Chinese spellings the recogniser produces over music.
WAKE_WORD_PATTERN: Final = (
    r"\bj[ae]r?v[ie]+s+h?\b|जार्विस|जारविस|जर्विस|જાર્વિસ|જારવિસ"
    r"|자비스|재비스|ジャービス|ジャーヴィス|ジャビス|贾维斯|賈維斯"
)
ASSISTANT_SPOKEN_NAME: Final = "Jarvis"  # spelling hint for the speech recogniser
