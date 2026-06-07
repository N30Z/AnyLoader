"""
Extractor for StreamRuby embed players (and its moflix-stream.fans mirror).

Same Dean Edwards packer scheme as MixDrop/VidHide: the embed page contains
an eval(function(p,a,c,k,e,d){...}) block that decodes to a JWPlayer setup
with a `file: "..."` source URL.

URL pattern: https://streamruby.com/{file_code}.html
"""

import re
from typing import Optional

from curl_cffi import requests

DOMAINS = ["streamruby.com", "stmruby.com", "rubystm.com", "rubyvid.com", "moflix-stream.fans"]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"

_PACKER_RE = re.compile(r"eval\(function\(p,a,c,k,e,d\)\{.*?\}\('(.*?)',(\d+),\d+,'([^']*)'\.split\('\|'\)\)\)", re.DOTALL)
_FILE_RE = re.compile(r'file\s*:\s*["\']([^"\']+)["\']')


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
        resp = requests.get(
            url,
            impersonate="chrome120",
            headers={"User-Agent": _UA, "Referer": url},
            timeout=15,
        )
        resp.raise_for_status()
        html = resp.text

        m = _PACKER_RE.search(html)
        script = _unpack(m.group(1), int(m.group(2)), m.group(3).split("|")) if m else html

        fm = _FILE_RE.search(script)
        return fm.group(1) if fm else None
    except Exception:
        return None
