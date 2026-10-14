import base64
import json
import re
from typing import Optional

from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

DOMAINS = [
    "byse.to", "byse.cc", "byse.sx", "byse.xyz", "byse.top", "byse.site",
    "bysezejataos.com",
]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

_M3U8_RE = re.compile(r"https?://[^'\"\s]+(?:\.m3u8)(?:\?[^'\"\s]*)?", re.IGNORECASE)
_B64_RE = re.compile(r"(?:base64_decode|atob)\(['\"]([A-Za-z0-9+/=\n]+)['\"]\)")
_JSON_SRC_RE = re.compile(r"['\"]source['\"]\s*[:=]\s*['\"]([^'\"]+)['\"]")


def _from_script_text(text: str) -> Optional[str]:
    # Look for explicit source JSON keys
    m = _JSON_SRC_RE.search(text)
    if m:
        return m.group(1)
    # Look for base64-encoded payloads
    m = _B64_RE.search(text)
    if m:
        try:
            dec = base64.b64decode(m.group(1)).decode(errors="ignore")
            mm = _M3U8_RE.search(dec)
            if mm:
                return mm.group(0)
        except Exception:
            pass
    # Look for direct m3u8 URLs inside JS
    m = _M3U8_RE.search(text)
    if m:
        return m.group(0)
    return None


def _b64url(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def _decrypt_playback(pb: dict) -> Optional[str]:
    """Decrypt the AES-256-GCM `playback` object of /api/videos/<code>/embed/playback.

    `key_parts` holds ~30 base64url strings, almost all 24-byte decoys. The real
    key is the two 16-byte parts; the order is not fixed, so try both.
    """
    from itertools import permutations

    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    parts = [_b64url(p) for p in pb["key_parts"]]
    real = [p for p in parts if len(p) == 16]
    keys = [a + b for a, b in permutations(real, 2)] if len(real) >= 2 else [b"".join(parts)]
    iv, payload = _b64url(pb["iv"]), _b64url(pb["payload"])
    for key in keys:
        try:
            plain = AESGCM(key).decrypt(iv, payload, None)
        except Exception:
            continue
        data = json.loads(plain.decode("utf-8", errors="ignore"))
        sources = data.get("sources") or []
        # Prefer HLS, otherwise first source; sources look like {"url": ..., "label": ...}
        for src in sources:
            if ".m3u8" in str(src.get("url", "")):
                return src["url"]
        return sources[0].get("url") if sources else None
    return None


def _extract_api(url: str) -> Optional[str]:
    """SPA player: code from /e/<code> or /d/<code> -> encrypted playback API."""
    parts = urlparse(url)
    code = parts.path.rstrip("/").rsplit("/", 1)[-1]
    if not code:
        return None
    origin = f"{parts.scheme}://{parts.netloc}"
    headers = {
        "User-Agent": _UA,
        "Referer": f"{origin}/e/{code}",
        "Accept": "application/json",
    }
    resp = requests.get(f"{origin}/api/videos/{code}/embed/playback", headers=headers, timeout=15)
    resp.raise_for_status()
    pb = resp.json().get("playback")
    return _decrypt_playback(pb) if pb else None


def extract(url: str) -> Optional[str]:
    """Resolve a Byse hoster URL to a playable media URL (m3u8/mp4).

    First tries the encrypted playback API used by the current player; falls
    back to heuristics on the page (m3u8 links, base64 payloads, redirects).

    Heuristics: inspect initial HTML for m3u8 links or embedded base64 payloads;
    follow redirects and inspect the resulting page for the same patterns.
    """
    try:
        api_url = _extract_api(url)
        if api_url:
            return api_url
    except Exception:
        pass
    try:
        headers = {"User-Agent": _UA, "Referer": url}
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()

        # Fast path: look in the initial response
        result = _from_script_text(resp.text)
        if result:
            return result

        # Search script tags
        soup = BeautifulSoup(resp.text, "html.parser")
        for s in soup.find_all("script"):
            if not s.string:
                continue
            result = _from_script_text(s.string)
            if result:
                return result

        # Look for meta-refresh or location redirects in HTML
        m = re.search(r"<meta[^>]+http-equiv=['\"]refresh['\"][^>]*content=['\"][^;]+;\s*url=([^'\"]+)['\"]", resp.text, re.IGNORECASE)
        if m:
            next_url = m.group(1)
            try:
                r2 = requests.get(next_url, headers=headers, timeout=15, allow_redirects=True)
                r2.raise_for_status()
                rtext = r2.text
                result = _from_script_text(rtext)
                if result:
                    return result
            except Exception:
                pass

        # Fallback: search the page for any m3u8 URL and return it
        m = _M3U8_RE.search(resp.text)
        if m:
            return m.group(0)

        # As a last resort, follow a HEAD/GET to let the server redirect and see final URL
        try:
            rfinal = requests.get(url, headers=headers, timeout=15, allow_redirects=True)
            final_url = rfinal.url
            if final_url and ".m3u8" in final_url:
                return final_url
        except Exception:
            pass

    except Exception:
        return None
    return None
