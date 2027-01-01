import hashlib
import json
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup

RSS_URL = "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=1"
SEEN_FILE = "seen_ids.json"

KEYWORDS = [
    "national park",
    "wildlife sanctuary",
    "bird sanctuary",
    "sanctuary",
    "tiger reserve",
    "biosphere reserve",
    "conservation reserve",
    "community reserve",
    "elephant reserve",
    "ramsar",
    "protected area",
    "kaziranga",
    "kuno",
    "keoladeo",
    "bhitarkanika",
    "gandhisagar",
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/rss+xml,application/xml,text/xml,text/html;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.pib.gov.in/",
}


def fetch_text(url: str) -> str | None:
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            raw = resp.read()
            return raw.decode("utf-8", errors="replace")
    except Exception as exc:
        print(f"Fetch failed for {url}: {exc}")
        return None


def send_telegram(token: str, chat_id: str, text: str) -> None:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({"chat_id": chat_id, "text": text}).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        resp.read()


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID")

    seen = set()
    if os.path.exists(SEEN_FILE):
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            seen = set(json.load(f))

    xml_data = fetch_text(RSS_URL)
    if not xml_data:
        raise SystemExit(1)

    root = ET.fromstring(xml_data)
    items = root.findall("./channel/item")
    new_seen = set(seen)

    for item in items:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not link:
            continue

        prid_match = re.search(r"PRID=(\d+)", link, re.IGNORECASE)
        item_id = prid_match.group(1) if prid_match else hashlib.sha256(link.encode()).hexdigest()[:16]
        if item_id in seen:
            continue

        new_seen.add(item_id)
        html = fetch_text(link)
        if not html:
            continue

        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style"]):
            tag.decompose()
        body_text = " ".join(soup.get_text(" ", strip=True).split())
        lower_text = body_text.lower()

        matches = [kw for kw in KEYWORDS if kw in lower_text]
        if matches:
            idx = lower_text.find(matches[0])
            start = max(0, idx - 90)
            end = min(len(body_text), idx + len(matches[0]) + 140)
            excerpt = body_text[start:end]
            msg = (
                "PIB Protected Area Alert\n\n"
                f"Title: {title}\n"
                f"Matched: {', '.join(matches)}\n"
                f"Excerpt: ...{excerpt}...\n"
                f"Link: {link}"
            )
            send_telegram(token, chat_id, msg)

        time.sleep(0.5)

    trimmed = list(new_seen)[-1500:]
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(trimmed, f)


if __name__ == "__main__":
    main()
