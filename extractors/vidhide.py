"""
Extractor for the VidHide family of embed players.

VidHide is rebranded/mirrored under many domains (filelions, dhtpre, the
moflix-stream.click embed, …) but they all serve the same packed-JS player:
the embed page contains a Dean Edwards packer eval(function(p,a,c,k,e,d){...})
block that decodes to a `links` JS object with signed HLS stream URLs keyed
as hls/hls2/hls3/hls4. We unpack the packer in Python and extract the m3u8
URL directly.

URL pattern: https://<domain>/embed/{file_code}
"""

import re
from typing import Optional
from urllib.parse import urlparse

from curl_cffi import requests

DOMAINS = [
    "moflix-stream.click",
    "filelions.to",
    "dhtpre.com",
    "peytonepre.com",
    "vidhideplus.com",
    "dingtezuni.com",
    "dintezuvio.com",
    "minochinos.com",
    "dr0pstream.com",
    "supervideo.cc",
]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

_PACKER_RE = re.compile(
    r"eval\(function\(p,a,c,k,e,d\)\{.*?\}\('(.*?)',(\d+),\d+,'([^']*)'\.split\('\|'\)\)\)",
    re.DOTALL,
)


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
        # VidHide checks Referer/Origin against the embed's own domain
        origin = f"{urlparse(url).scheme}://{urlparse(url).netloc}"

        resp = requests.get(
            url,
            impersonate="chrome120",
            headers={"User-Agent": _UA, "Referer": origin + "/", "Origin": origin},
            timeout=15,
        )
        resp.raise_for_status()
        html = resp.text

        m = _PACKER_RE.search(html)
        if not m:
            return None

        decoded = _unpack(m.group(1), int(m.group(2)), m.group(3).split("|"))

        # Prefer hls4 → hls2 (JWPlayer fallback order), must have .m3u8
        for key in ("hls4", "hls2", "hls3", "hls"):
            km = re.search(rf'"{key}"\s*:\s*"([^"]+\.m3u8[^"]*)"', decoded)
            if km:
                return km.group(1)

        # Any m3u8 URL in the decoded script
        km = re.search(r'"(https?://[^"]+\.m3u8[^"]*)"', decoded)
        return km.group(1) if km else None
    except Exception:
        return None
