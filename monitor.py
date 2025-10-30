#!/usr/bin/env python3
"""
BWR North Carolina registration monitor + Twilio SMS alert.

What it does
------------
- Checks the BWR NC site, BikeReg search, and official social pages for phrases
  indicating that NC registration is open (e.g., "Register now", "Registration opens",
  or a visible "Register" button/link).
- If found, sends you an SMS via Twilio.
- Maintains a small cache file to avoid duplicate alerts.

Environment variables required
------------------------------
TWILIO_ACCOUNT_SID  : Your Twilio Account SID
TWILIO_AUTH_TOKEN   : Your Twilio Auth Token
TWILIO_FROM         : Your Twilio phone number in E.164 (e.g., +12345550123)
ALERT_TO            : Your mobile number in E.164

Optional:
KEYWORDS            : Comma-separated extra keywords to trigger alerts (case-insensitive).
LOG_LEVEL           : INFO|DEBUG (default INFO)

Run
---
pip install -r requirements.txt
python monitor.py

Cron/GitHub Actions
-------------------
See .github/workflows/bwr-alert.yml for a pre-baked CI schedule.
"""

import os
import re
import sys
import time
import json
import hashlib
from pathlib import Path
from typing import List, Tuple
import requests
from bs4 import BeautifulSoup
from twilio.rest import Client
import logging

# ---------- Config ----------

URLS = [
    # Official BWR NC pages
    "https://www.belgianwaffleride.bike/pages/northcarolina",
    "https://www.belgianwaffleride.bike/pages/event-info",
    # BikeReg (search landing; dynamic, but often returns HTML list)
    "https://www.bikereg.com/search?term=Belgian%20Waffle%20Ride%20North%20Carolina",
    # Socials: lightweight/mobile where possible
    "https://m.facebook.com/BelgianWaffleRide/posts",
    "https://www.instagram.com/belgianwaffleride/",
]

DEFAULT_KEYWORDS = [
    # signals we care about; case-insensitive
    r"register now",
    r"hump day",
    r"registration opens",
    r"registration open",
    r"registration is open",
    r"reg now",
    r"sign up now",
    r"nc registration",
    r"north carolina registration",
    r"asheville registration",
    r"bwr nc registration",
    r"register\b",  # generic but useful when paired with context window
]

CONTEXT_WINDOW_CHARS = 1800  # limit page text processing to avoid noise
TIMEOUT = 25
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; BWR-NC-Monitor/1.0; +https://example.com)"
}

CACHE_FILE = Path(".bwr_nc_sms_cache.json")
EVENT_KEY = "bwr_nc_registration_open"

# ---------- Helpers ----------

def log_setup():
    level = os.getenv("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(level=getattr(logging, level, logging.INFO), format="%(levelname)s: %(message)s")

def read_cache() -> dict:
    if CACHE_FILE.exists():
        try:
            return json.loads(CACHE_FILE.read_text())
        except Exception:
            return {}
    return {}

def write_cache(cache: dict) -> None:
    CACHE_FILE.write_text(json.dumps(cache, indent=2))

def fetch(url: str) -> Tuple[str, str]:
    """Return (url, text) with best-effort HTML fetch. Trim very long documents."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        text = resp.text
        if len(text) > CONTEXT_WINDOW_CHARS:
            text = text[:CONTEXT_WINDOW_CHARS]
        return url, text
    except Exception as e:
        logging.warning("Fetch failed for %s: %s", url, e)
        return url, ""

def extract_visible_text(html: str) -> str:
    if not html:
        return ""
    try:
        soup = BeautifulSoup(html, "html.parser")
        # Remove script/style/noscript
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = soup.get_text("\n", strip=True)
        # Deduplicate whitespace
        text = re.sub(r"\s+\n", "\n", text)
        text = re.sub(r"[ \t]{2,}", " ", text)
        return text
    except Exception:
        return html  # fallback

def detect_signals(text: str, keywords: List[str]) -> List[str]:
    found = []
    lower = text.lower()
    for kw in keywords:
        if re.search(kw, lower):
            found.append(kw)
    # Heuristic boost: look for 'nc' or 'north carolina' near 'register'
    if re.search(r"(north carolina|asheville|nc|sonoran).{0,40}register|register.{0,40}(north carolina|asheville|nc|sonoran)", lower):
        if "register (proximity nc)" not in found:
            found.append("register (proximity nc)")
    return found

def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8", "ignore")).hexdigest()[:12]

def twilio_send(body: str) -> None:
    sid = os.environ["TWILIO_ACCOUNT_SID"]
    token = os.environ["TWILIO_AUTH_TOKEN"]
    from_num = os.environ["TWILIO_FROM"]
    to_num = os.environ["ALERT_TO"]
    client = Client(sid, token)
    client.messages.create(to=to_num, from_=from_num, body=body)

def main():
    log_setup()
    required = ["TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM", "ALERT_TO"]
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        logging.error("Missing environment variables: %s", ", ".join(missing))
        sys.exit(2)

    extra_kws = [s.strip() for s in os.getenv("KEYWORDS", "").split(",") if s.strip()]
    keywords = DEFAULT_KEYWORDS + [re.escape(k.lower()) for k in extra_kws]

    # Load cache
    cache = read_cache()
    last_signature = cache.get(EVENT_KEY)

    alerts = []
    for url in URLS:
        u, html = fetch(url)
        text = extract_visible_text(html)
        signals = detect_signals(text, keywords)
        if signals:
            snippet = text[:400].replace("\n", " ")  # tiny preview
            alerts.append({
                "url": u,
                "signals": signals,
                "snippet": snippet
            })
            logging.info("Signals at %s: %s", u, signals)

    if not alerts:
        logging.info("No registration-open signals detected.")
        return

    # Create a signature so we don't spam repeated alerts on unchanged content
    signature_input = json.dumps(alerts, sort_keys=True)
    signature = sha(signature_input)

    if signature == last_signature:
        logging.info("Signals unchanged since last run; skipping SMS.")
        return

    # Compose message
    parts = ["BWR NC: Possible registration OPEN signal detected!"]
    for a in alerts[:4]:  # limit SMS length
        parts.append(f"- {a['url']} [{', '.join(a['signals'])}]")
    msg = "\n".join(parts)

    try:
        twilio_send(msg)
        logging.info("SMS sent.")
        cache[EVENT_KEY] = signature
        write_cache(cache)
    except Exception as e:
        logging.error("Failed to send SMS: %s", e)
        sys.exit(1)

if __name__ == "__main__":
    main()
