"""
Extractor for MixDrop embed players.

The embed page contains a Dean Edwards packer eval(function(p,a,c,k,e,d){...})
block that decodes to a script assigning the stream URL to a `wurl` variable.
We unpack the packer in Python and pull `wurl` out with a regex.

URL pattern: https://mixdrop.co/e/{file_code}  (also reachable via /f/{file_code})
"""

import re
from typing import Optional

from curl_cffi import requests

DOMAINS = [
    "mixdrop.co", "mixdrop.bz", "mixdrop.ag", "mixdrop.ch", "mixdrop.to",
    "mixdrop.cv", "mxdrop.to", "mixdrop.club", "m1xdrop.net",
    "miiixdrop.net", "miixdrop.net",
]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

_PACKER_RE = re.compile(
    r"eval\(function\(p,a,c,k,e,d\)\{.*?\}\('(.*?)',(\d+),\d+,'([^']*)'\.split\('\|'\)(?:,\d+,\{\})?\)\)",
    re.DOTALL,
)
_WURL_RE = re.compile(r'wurl.*?=.*?"(.*?)"')

# strip "/f/" → "/e/", normalize the .club mirror to .ag, and drop trailing query/fragment
_CANONICALIZE_RE = re.compile(r"^(https?://[^/]+/e/[^/?#]+).*$", re.IGNORECASE)


def _unpack(code: str, base: int, keys: list) -> str:
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"

    def _to_int(s: str) -> int:
        n = 0
        for ch in s:
            n = n * base + digits.index(ch)
        return n

    def _replace(m: re.Match) -> str:
        try:
            idx = _to_int(m.group(0))
            return keys[idx] if idx < len(keys) and keys[idx] else m.group(0)
        except (ValueError, IndexError):
            return m.group(0)

    return re.sub(r"[0-9a-z]+", _replace, code)


def extract(url: str) -> Optional[str]:
    try:
        embed_url = url.replace("/f/", "/e/").replace(".club/", ".ag/")
        embed_url = _CANONICALIZE_RE.sub(r"\1", embed_url)

        resp = requests.get(
            embed_url,
            impersonate="chrome120",
            headers={"User-Agent": _UA, "Referer": embed_url, "X-Requested-With": "XMLHttpRequest"},
            timeout=15,
        )
        resp.raise_for_status()
        html = resp.text

        m = _PACKER_RE.search(html)
        script = _unpack(m.group(1), int(m.group(2)), m.group(3).split("|")) if m else html

        wm = _WURL_RE.search(script)
        if not wm:
            return None
        source_url = wm.group(1)

        if source_url.startswith("//"):
            return "https:" + source_url
        if source_url.startswith("http"):
            return source_url
        return "https://" + source_url
    except Exception:
        return None
