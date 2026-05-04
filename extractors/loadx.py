import json
from typing import Optional
from urllib.parse import urlparse

import requests

DOMAINS = ["loadx.ws", "loadx.net", "loadx.to"]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"


def extract(url: str) -> Optional[str]:
    try:
        # Follow redirects to get the final URL with the real ID hash
        head = requests.head(url, headers={"User-Agent": _UA}, allow_redirects=True,
                             verify=False, timeout=15)
        head.raise_for_status()

        parsed = urlparse(head.url)
        parts = parsed.path.split("/")
        if len(parts) < 3:
            return None
        id_hash = parts[2]
        host = parsed.netloc

        api_url = f"https://{host}/player/index.php?data={id_hash}&do=getVideo"
        api_resp = requests.post(
            api_url,
            headers={"User-Agent": _UA, "X-Requested-With": "XMLHttpRequest"},
            verify=False,
            timeout=15,
        )
        api_resp.raise_for_status()

        data = json.loads(api_resp.text)
        video_url = data.get("videoSource", "").strip()
        return video_url or None
    except Exception:
        return None
