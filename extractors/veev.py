import base64
import re
from typing import Optional

import requests

DOMAINS = ["veev.to"]

_FILE_CODE_RE = re.compile(r"/e/([A-Za-z0-9]+)")
_REAL_FC_RE = re.compile(r'window\._vvto\[[^\]]+\]\s*=\s*"([^"]+)"')
_STREAM_RE = re.compile(
    r"https://prx-[A-Za-z0-9]+-\d+\.veevcdn\.co/px/[A-Za-z0-9_\-]+\?osr=[^\s\"'<>]+"
)
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Encoding": "gzip, deflate",
    "Accept-Language": "en-US,en;q=0.5",
    "Connection": "keep-alive",
}


def _lzw_decompress(s: str) -> str:
    """LZW decompress veev.to token (Unicode codepoints > 255 are dict indices)."""
    k = list(s)
    if not k:
        return ""
    D: dict = {}
    C = k[0]
    M = C
    U = [C]
    y = 256
    for G in range(1, len(k)):
        Y = ord(k[G])
        I = k[G] if Y < 256 else D.get(Y, M + C)
        U.append(I)
        C = I[0]
        D[y] = M + C
        y += 1
        M = I
    return "".join(U)


def _is_hex(s: str) -> bool:
    return bool(s) and len(s) % 2 == 0 and all(c in "0123456789abcdefABCDEF" for c in s)


def _decode_dv_s(s: str) -> Optional[str]:
    """Decode dv[0].s: LZW → hex → strip 'dXRmOA==' marker(s) → base64 → URL."""
    try:
        data: str | bytes = bytes.fromhex(_lzw_decompress(s))
        while True:
            if not isinstance(data, bytes) or not data.startswith(b"dXRmOA=="):
                break
            data = data[8:]
            try:
                txt = data.decode("ascii")
            except Exception:
                break
            if _is_hex(txt):
                data = bytes.fromhex(txt)
            else:
                data = txt  # already base64 string — stop unwrapping
                break
        if isinstance(data, bytes):
            data = data.decode("ascii", "ignore")
        data += "=" * (-len(data) % 4)
        url = base64.b64decode(data).decode("utf-8", "ignore")
        return url if "veevcdn.co" in url else None
    except Exception:
        return None


def extract(url: str) -> Optional[str]:
    try:
        s = requests.Session()
        s.headers.update(_HEADERS)

        resp = s.get(url, timeout=15, allow_redirects=True)
        resp.raise_for_status()
        html = resp.text

        # Fast path: stream URL already present in page HTML
        m = _STREAM_RE.search(html)
        if m:
            return m.group(0)

        fc_m = _REAL_FC_RE.search(html)
        if not fc_m:
            return None

        file_code_m = _FILE_CODE_RE.search(url)
        file_code = file_code_m.group(1) if file_code_m else ""
        ch = _lzw_decompress(fc_m.group(1))

        # Prime server session
        try:
            s.get("https://veev.to/dl?op=player_api&cmd=gvnp", timeout=10)
        except Exception:
            pass

        api_resp = s.get(
            "https://veev.to/dl",
            params={
                "op": "player_api",
                "cmd": "gi",
                "file_code": file_code,
                "r": "",
                "ch": ch,
                "ie": "1",
            },
            headers={**dict(s.headers), "Referer": url, "Origin": "https://veev.to"},
            timeout=15,
        )
        api_resp.raise_for_status()

        data = api_resp.json()
        s_enc = data.get("file", {}).get("dv", [{}])[0].get("s")
        if not s_enc:
            return None
        return _decode_dv_s(s_enc)
    except Exception:
        return None
