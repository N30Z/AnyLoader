import re
from typing import Optional

import requests

DOMAINS = ["luluvdo.com"]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
_FILE_RE = re.compile(r'file:\s*"([^"]+)"')


def extract(url: str) -> Optional[str]:
    try:
        # Extract ID from URL path (last segment, strip query params)
        luluvdo_id = url.rstrip("/").split("/")[-1].split("?")[0]
        if not luluvdo_id:
            return None

        embed_url = (
            f"https://luluvdo.com/dl?op=embed"
            f"&file_code={luluvdo_id}&embed=1&referer=luluvdo.com&adb=0"
        )
        headers = {
            "User-Agent": _UA,
            "Origin": "https://luluvdo.com",
            "Referer": "https://luluvdo.com/",
        }
        resp = requests.get(embed_url, headers=headers, timeout=15)
        resp.raise_for_status()

        matches = _FILE_RE.findall(resp.text)
        return matches[0].strip() if matches else None
    except Exception:
        return None
