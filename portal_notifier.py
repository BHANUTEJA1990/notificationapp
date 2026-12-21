"""
Portal Notifier - get a phone notification when new information appears on a web page.

1. Install the free "ntfy" app on your phone (Android / iOS) and subscribe to a
   private topic name, e.g.  bhanu-portal-alerts-7391  (make it long and unguessable).
2. pip install requests beautifulsoup4
3. Edit the CONFIG section below, then run:  python portal_notifier.py
   Keep it running (or schedule it) - it checks every few minutes.

The first run only records what is currently on the page (no notification).
After that, every NEW item triggers a push notification.
"""

import hashlib
import json
import os
import time

import requests
from bs4 import BeautifulSoup

# Use the Windows certificate store (fixes "unable to get local issuer certificate"
# on sites that don't send their full certificate chain). Needs: pip install truststore
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

# ----------------------------- CONFIG ---------------------------------------
URL = "https://portal-psc.ap.gov.in"   # page to watch
CSS_SELECTOR = ""            # e.g. "table tr", ".notice-item", "ul.updates li"
                             # leave "" to watch every line of text on the page
NTFY_TOPIC = "bhanu-portal-alerts-7391"
CHECK_EVERY_MINUTES = 5

COOKIE = ""                  # only if the portal needs login: paste the Cookie header value
STATE_FILE = "portal_notifier_state.json"
VERIFY_SSL = True            # set to False ONLY if the certificate error persists
                             # (fine for reading a public page, never use with logins)
# ----------------------------------------------------------------------------

if not VERIFY_SSL:
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

HEADERS = {"User-Agent": "Mozilla/5.0 (PortalNotifier)"}
if COOKIE:
    HEADERS["Cookie"] = COOKIE


def fetch_items():
    r = requests.get(URL, headers=HEADERS, timeout=30, verify=VERIFY_SSL)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    if CSS_SELECTOR:
        nodes = soup.select(CSS_SELECTOR)
        items = [" ".join(n.get_text(" ", strip=True).split()) for n in nodes]
    else:
        items = [" ".join(line.split()) for line in soup.get_text("\n").splitlines()]
    return [i for i in items if i]


def key(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def load_seen():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return None


def save_seen(seen):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(seen), f)


def notify(title, message):
    requests.post(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=message[:3500].encode("utf-8"),
        headers={"Title": title, "Click": URL, "Priority": "high", "Tags": "bell"},
        timeout=30,
    )


def check_once():
    items = fetch_items()
    current = {key(i): i for i in items}
    seen = load_seen()

    if seen is None:  # first run: just remember what's there
        save_seen(set(current))
        print(f"Baseline saved ({len(current)} items). You'll be notified of new ones.")
        return

    new = [text for k, text in current.items() if k not in seen]
    if new:
        body = "\n\n".join(f"• {t[:300]}" for t in new[:10])
        if len(new) > 10:
            body += f"\n…and {len(new) - 10} more"
        notify(f"{len(new)} new update(s) on portal", body)
        print(f"Notified about {len(new)} new item(s).")
    else:
        print("No new items.")
    save_seen(seen | set(current))


if __name__ == "__main__":
    print(f"Watching {URL} every {CHECK_EVERY_MINUTES} min. Press Ctrl+C to stop.")
    while True:
        try:
            check_once()
        except Exception as e:
            print("Check failed:", e)
        time.sleep(CHECK_EVERY_MINUTES * 60)
