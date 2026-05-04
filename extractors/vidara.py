import re
import requests

DOMAINS = ["vidara.to", "vidara.so"]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
_HEADERS = {"User-Agent": _UA}
_API_URL = "https://vidara.so/api/stream"
_ID_RE = re.compile(r'/(?:v|e)/([A-Za-z0-9]+)')


def extract(url: str) -> str | None:
    try:
        m = _ID_RE.search(url)
        if not m:
            return None
        filecode = m.group(1)

        resp = requests.post(
            _API_URL,
            json={"filecode": filecode, "device": "web"},
            headers={
                **_HEADERS,
                "Referer": f"https://vidara.so/e/{filecode}",
                "Origin": "https://vidara.so",
            },
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("streaming_url") or None
    except Exception:
        return None
