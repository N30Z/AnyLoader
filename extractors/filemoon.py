import re
from typing import Optional
from urllib.parse import urljoin

import jsbeautifier
import requests
from bs4 import BeautifulSoup

DOMAINS = ["filemoon.to", "filemoon.sx", "filemoon.in"]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
_FILE_RE = re.compile(r'file:\s*"([^"]+)"')


def _get_iframe_src(html: str, base_url: str) -> Optional[str]:
    soup = BeautifulSoup(html, "html.parser")
    iframe = soup.find("iframe")
    if iframe and iframe.get("src"):
        return urljoin(base_url, iframe["src"])

    # Fallback: find embed URL in scripts
    pattern = re.compile(r"(https?:)?//[^\s'\"]+/(?:e|d)/[A-Za-z0-9_-]+")
    for script in soup.find_all("script"):
        text = script.string or script.get_text() or ""
        m = pattern.search(text)
        if m:
            candidate = m.group(0)
            if candidate.startswith("//"):
                candidate = "https:" + candidate
            return candidate

    m = re.search(r'https?://[^"\']+/(?:e|d)/[A-Za-z0-9_-]+', html)
    return m.group(0) if m else None


def extract(url: str) -> Optional[str]:
    try:
        headers = {"referer": "https://filemoon.to/", "user-agent": _UA}
        download_url = url.replace("/e/", "/d/") if "/e/" in url else url
        embed_fallback = url.replace("/d/", "/e/", 1) if "/d/" in url else url

        iframe_src = None
        try:
            resp = requests.get(download_url, headers={"User-Agent": _UA}, timeout=15)
            resp.raise_for_status()
            iframe_src = _get_iframe_src(resp.text, download_url)
        except Exception:
            pass

        if not iframe_src:
            iframe_src = embed_fallback

        iframe_resp = requests.get(iframe_src, headers=headers, timeout=15)
        iframe_resp.raise_for_status()

        beautified = jsbeautifier.beautify(iframe_resp.text)
        matches = _FILE_RE.findall(beautified)
        return matches[0] if matches else None
    except Exception:
        return None
