import base64
import binascii
import json
import re
from typing import Optional
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

import requests
from bs4 import BeautifulSoup

DOMAINS = [
    "voe.sx", "voe.pm", "voe.wtf", "voe.bar", "voe.how",
    "voe.net", "voe.run", "voe.press",
    "bryantenunder.com", "teresapoliticallearn.com",
]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
_REDIRECT_RE = re.compile(r"https?://[^'\"<>]+")
_B64_RE = re.compile(r"var a168c='([^']+)'")
_HLS_RE = re.compile(r"'hls': '(?P<hls>[^']+)'")
_JUNK = ["@$", "^^", "~@", "%?", "*~", "!!", "#&"]


def _rot13(s: str) -> str:
    out = []
    for c in s:
        code = ord(c)
        if 65 <= code <= 90:
            code = (code - 65 + 13) % 26 + 65
        elif 97 <= code <= 122:
            code = (code - 97 + 13) % 26 + 97
        out.append(chr(code))
    return "".join(out)


def _decode_voe(encoded: str) -> Optional[dict]:
    try:
        s = _rot13(encoded)
        for junk in _JUNK:
            s = s.replace(junk, "_")
        s = s.replace("_", "")
        s = base64.b64decode(s).decode()
        s = "".join(chr(ord(c) - 3) for c in s)
        s = base64.b64decode(s[::-1]).decode()
        return json.loads(s)
    except Exception:
        return None


def _from_script(html: str) -> Optional[str]:
    try:
        script = BeautifulSoup(html, "html.parser").find("script", type="application/json")
        if script and script.text:
            data = _decode_voe(script.text[2:-2])
            if data:
                return data.get("source")
    except Exception:
        pass
    return None


def _fetch_html(redirect_url: str, parts: list, referer: str) -> Optional[str]:
    req_headers = {"User-Agent": _UA, "Referer": referer}
    try:
        with urlopen(Request(redirect_url, headers=req_headers), timeout=15) as r:
            return r.read().decode()
    except HTTPError as err:
        if err.code == 404 and len(parts) >= 3:
            alt = f"{parts[0]}//{parts[2]}/e/{parts[-1]}"
            try:
                with urlopen(Request(alt, headers=req_headers), timeout=15) as r:
                    return r.read().decode()
            except Exception:
                return None
        return None
    except Exception:
        return None


def extract(url: str) -> Optional[str]:
    try:
        headers = {"User-Agent": _UA}
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()

        # Fast path: script-tag extraction on initial response
        result = _from_script(resp.text)
        if result:
            return result

        # Find redirect URL
        m = _REDIRECT_RE.search(resp.text)
        if not m:
            return None
        redirect_url = m.group(0)

        # Follow redirect. Browsers send the page we came from (voe.sx) as Referer
        # to the mirror; keep the mirror's own origin as a fallback.
        parts = redirect_url.strip().split("/")
        own_origin = f"{parts[0]}//{parts[2]}/" if len(parts) >= 3 else None
        src = urlparse(url)
        referers = [f"{src.scheme}://{src.netloc}/", own_origin]
        html = None
        for ref in dict.fromkeys(r for r in referers if r):
            html = _fetch_html(redirect_url, parts, ref)
            if html:
                break
        if not html:
            return None

        # Method 1: script tag
        result = _from_script(html)
        if result:
            return result

        # Method 2: base64 variable
        m = _B64_RE.search(html)
        if m:
            try:
                data = json.loads(base64.b64decode(m.group(1)).decode()[::-1])
                if data.get("source"):
                    return data["source"]
            except Exception:
                pass

        # Method 3: HLS source
        m = _HLS_RE.search(html)
        if m:
            try:
                return base64.b64decode(m.group("hls")).decode()
            except Exception:
                pass

        return None
    except Exception:
        return None
