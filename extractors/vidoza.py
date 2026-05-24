import re
from typing import Optional

import requests
from bs4 import BeautifulSoup

DOMAINS = ["vidoza.net", "vidoza.org", "videzz.net"]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
_SRC_RE = re.compile(r'src:\s*"([^"]+)"')


def extract(url: str) -> Optional[str]:
    try:
        resp = requests.get(url, headers={"User-Agent": _UA}, timeout=15)
        resp.raise_for_status()
        html = resp.text

        if "sourcesCode:" in html:
            m = _SRC_RE.search(html)
            if m:
                return m.group(1)

        for script in BeautifulSoup(html, "html.parser").find_all("script", string=True):
            if "sourcesCode:" in script.string:
                m = _SRC_RE.search(script.string)
                if m:
                    return m.group(1)

        return None
    except Exception:
        return None
