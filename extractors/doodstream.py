import random
import re
import time
from typing import Optional
from urllib.parse import urljoin, urlparse

import requests

DOMAINS = [
    "dood.li", "dood.la", "dood.to", "dood.watch",
    "doodstream.com", "dood.wf", "dood.cx", "dood.sh",
    "playmogo.com", "vide0.net",
]

_BASE = "https://dood.li"
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
_PASS_RE = re.compile(r"\$\.get\('([^']*\/pass_md5\/[^']*)'" )
_TOKEN_RE = re.compile(r"token=([a-zA-Z0-9]+)")
_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"

# playmogo.com gates its embeds behind a Cloudflare Turnstile widget
# (rendered into #turnstile-container after clicking the play button).
# When the standard HTTP fetch lands on that challenge page instead of the
# real embed markup, we fall back to a browser-based resolve.
_TURNSTILE_DOMAINS = {"playmogo.com", "vide0.net"}
_TURNSTILE_MARKERS = ("turnstile-container", "cf-turnstile", "challenges.cloudflare.com")


def _build_stream_url(html: str, headers: dict) -> Optional[str]:
    pass_m = _PASS_RE.search(html)
    token_m = _TOKEN_RE.search(html)
    if not pass_m or not token_m:
        return None

    pass_url = pass_m.group(1)
    if not pass_url.startswith("http"):
        pass_url = urljoin(_BASE, pass_url)
    token = token_m.group(1)

    md5_resp = requests.get(pass_url, headers=headers, timeout=15)
    md5_resp.raise_for_status()
    base = md5_resp.text.strip()
    if not base:
        return None

    rand = "".join(random.choice(_CHARS) for _ in range(10))
    return f"{base}{rand}?token={token}&expiry={int(time.time())}"


def extract(url: str) -> Optional[str]:
    try:
        headers = {"User-Agent": _UA, "Referer": f"{_BASE}/"}
        resp = requests.get(url, headers=headers, timeout=15)
        html = resp.text

        # Mirror domains (e.g. vide0.net) redirect to the real host, so judge by
        # the final URL. A Cloudflare challenge answers 403, which must not abort
        # before the browser fallback below.
        final_url = str(resp.url)
        domain = urlparse(final_url).netloc.lower().removeprefix("www.")
        challenged = domain in _TURNSTILE_DOMAINS and any(m in html for m in _TURNSTILE_MARKERS)
        if not challenged:
            resp.raise_for_status()
            stream_url = _build_stream_url(html, headers)
            if stream_url:
                return stream_url
            return None

        from extractors.playmogo_resolve import resolve_html

        challenged_html = resolve_html(final_url)
        if challenged_html:
            return _build_stream_url(challenged_html, headers)
        return None
    except Exception:
        return None
