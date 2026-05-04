import re
from typing import Optional

import requests
from bs4 import BeautifulSoup

DOMAINS = ["vidmoly.to", "vidmoly.com"]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
_FILE_RE = re.compile(r'file:\s*"(https?://[^"]+)"')


def extract(url: str) -> Optional[str]:
    try:
        resp = requests.get(url, headers={"User-Agent": _UA}, timeout=15)
        resp.raise_for_status()

        m = _FILE_RE.search(resp.text)
        if m:
            return m.group(1)

        for script in BeautifulSoup(resp.text, "html.parser").find_all("script", string=True):
            m = _FILE_RE.search(script.string)
            if m:
                return m.group(1)

        return None
    except Exception:
        return None
