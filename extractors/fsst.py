"""
Extractor for fsst.online and incvideo1.online (PlayerJS embeds).

fsst.online/embed/{id}/ redirects to incvideo1.online/embed/{id}/, which
serves a Playerjs page with direct MP4 URLs embedded in the page source:

  var player = new Playerjs({
    file: "[360p]https://...360p.mp4/,[720p]https://...720p.mp4/",
    ...
  });

The extractor fetches the embed page (following redirects) and parses the
highest-quality MP4 URL out of the `file` attribute.
"""

import re
import requests
from urllib.parse import urlparse

DOMAINS = ["fsst.online", "incvideo1.online", "moflix.rpmplay.xyz", "moflix.upns.xyz"]

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "text/html,application/xhtml+xml,*/*",
}

_QUALITY_ORDER = ["1080p", "720p", "480p", "360p", "240p"]

# Matches the file:"..." or file:'...' property inside a Playerjs constructor
_FILE_RE = re.compile(r"""['"]\s*file\s*['"]\s*:\s*['"](.*?)['"]""", re.DOTALL)

# Matches one quality entry: [label]url
_QUALITY_RE = re.compile(r'\[([^\]]+)\]\s*(https?://[^\s,\[\'\"]+)')


def extract(url: str) -> str | None:
    try:
        domain = urlparse(url).netloc
        referer = (
            "https://moflix-stream.xyz/"
            if "moflix" in domain
            else "https://kinoger.com/"
        )
        resp = requests.get(
            url,
            headers={**_HEADERS, "Referer": referer},
            allow_redirects=True,
            timeout=15,
        )
        resp.raise_for_status()
        html = resp.text

        m = _FILE_RE.search(html)
        if not m:
            # Fallback: look for `file:` without quotes around key
            m2 = re.search(r'file\s*:\s*["\']([^"\']+)["\']', html)
            raw = m2.group(1) if m2 else None
        else:
            raw = m.group(1)

        if not raw:
            return None

        raw = raw.replace("\\n", "").replace("\\t", "").strip()

        qualities = _QUALITY_RE.findall(raw)
        if qualities:
            # Sort by preferred quality order
            quality_map = {label.lower(): url for label, url in qualities}
            for q in _QUALITY_ORDER:
                if q in quality_map:
                    return quality_map[q].rstrip("/")
            # Return best available
            return qualities[-1][1].rstrip("/")

        # No quality labels — treat the whole thing as a direct URL
        if raw.startswith("http") and any(
            ext in raw for ext in (".mp4", ".mkv", ".webm", ".m3u8")
        ):
            return raw.rstrip("/")

        return None
    except Exception:
        return None
