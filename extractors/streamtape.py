import re
from typing import Optional

import requests

DOMAINS = ["streamtape.com", "streamtape.net", "streamtape.to", "streamtape.xyz"]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
_PATTERNS = [
    r'<source[^>]+src="(https?://[^"]+\.(?:mp4|mkv|webm))"',
    r'file\s*:\s*"(https?://[^"]+\.(?:mp4|mkv|webm))"',
    r'"url"\s*:\s*"(https?://[^"]+\.(?:mp4|mkv|webm))"',
    r'(https?://[^\s"\']+\.(?:mp4|mkv|webm))',
]


def _find_url(html: str) -> Optional[str]:
    if re.search(r"video not found|video was deleted|not found", html, re.I):
        return None
    for pat in _PATTERNS:
        m = re.search(pat, html, re.I)
        if m:
            return m.group(1).replace("\\/", "/")
    return None


def extract(url: str) -> Optional[str]:
    try:
        resp = requests.get(url, headers={"User-Agent": _UA}, timeout=15)
        resp.raise_for_status()
        result = _find_url(resp.text)
        if result:
            return result

        # Try API endpoint if referenced in page
        api_m = re.search(r'"(https?://(?:www\.)?streamtape\.com/api/[^"\']+)"', resp.text)
        if api_m:
            api_resp = requests.get(api_m.group(1), headers={"User-Agent": _UA}, timeout=15)
            api_resp.raise_for_status()
            return _find_url(api_resp.text)

        return None
    except Exception:
        return None
