import base64
import re
from typing import Optional

import requests

DOMAINS = ["speedfiles.net", "speedfiles.cc"]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
_ENCODED_RE = re.compile(r'var _0x5opu234 = "(?P<data>.*?)";')
_DOWN_INDICATOR = '<span class="inline-block">Web server is down</span>'


def _decode(encoded: str) -> Optional[str]:
    try:
        # step 1: base64 decode
        s = base64.b64decode(encoded).decode()
        # step 2: swap case + reverse
        s = s.swapcase()[::-1]
        # step 3: base64 decode + reverse
        s = base64.b64decode(s).decode()[::-1]
        # step 4: hex → chars
        if len(s) % 2 != 0:
            return None
        s = "".join(chr(int(s[i:i+2], 16)) for i in range(0, len(s), 2))
        # step 5: shift chars by -3
        s = "".join(chr(ord(c) - 3) for c in s)
        # step 6: swap case + reverse + base64 decode
        s = base64.b64decode(s.swapcase()[::-1]).decode()
        return s or None
    except Exception:
        return None


def extract(url: str) -> Optional[str]:
    try:
        resp = requests.get(url, headers={"User-Agent": _UA}, timeout=15)
        resp.raise_for_status()

        if _DOWN_INDICATOR in resp.text:
            return None

        m = _ENCODED_RE.search(resp.text)
        if not m:
            return None

        return _decode(m.group("data"))
    except Exception:
        return None
