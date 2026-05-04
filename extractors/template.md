# Extractor Module — Build Instructions

This file is a guide for an AI agent building a new extractor module for AnyLoader.
Extractor modules live in `extractors/` and are auto-loaded at runtime.
Each module handles one video hoster (e.g., voe.sx, doodstream.com, streamtape.com).

An extractor receives a hoster page URL (e.g., `https://voe.sx/abc123`) and returns
the direct, streamable media URL (an `.m3u8` playlist or a direct `.mp4` link).

---

## Step 1 — Gather hoster-specific information

Obtain an example URL for the target hoster (from a site module result or manually).
Open it in a browser with DevTools → Network and Sources tabs open.

### Locate the media URL

Work through these in order — stop when you find it:

1. **`<video>` / `<source>` tag** — Inspect the page HTML for a `<video>` or `<source src="...">` tag.
   If present, the `src` attribute is the direct media URL. Note whether it is `.m3u8` or `.mp4`.

2. **JavaScript variable** — View the page source (`Ctrl+U`). Search for common variable names:
   `source`, `file`, `src`, `stream`, `hls`, `mp4`, `m3u8`.
   Example: `var hls = "https://cdn.example.com/video.m3u8";`
   Note the variable name and any surrounding context.

3. **Obfuscated variable** — If the URL looks like `atob(...)`, reversed, or base64-encoded,
   decode it manually in the browser console and record the decoding steps.
   Example: `atob("aHR0cHM6...")` → base64 decode → real URL.

4. **API / XHR request** — Open DevTools → Network tab, reload the page, filter by XHR/Fetch.
   Look for a request that returns a JSON object containing a URL ending in `.m3u8` or `.mp4`.
   Record the full request URL, method (GET/POST), and any required headers or POST body.

5. **`<iframe>` embed** — If the video is inside an iframe, follow the iframe `src` URL and
   repeat steps 1–4 for that page.

### Additional information to collect

6. **All known domains** — Does the hoster use multiple domains (e.g., `voe.sx`, `voe.pm`, `voe.wtf`)?
   List all of them — the module will claim all of them.

7. **Required headers** — Does the media URL require a `Referer` header to load?
   Check by copying the URL into a new tab and seeing if it loads, or by inspecting the
   video player's network requests.

8. **Redirect chain** — Does the hoster page redirect before showing the player?
   If so, set `allow_redirects=True` and follow the chain.

---

## Step 2 — Implement the module

Create the file `extractors/<hostname>.py` (use the primary domain without TLD, e.g. `voe.py`).

### Required interface

```python
DOMAINS = ["voe.sx", "voe.pm"]   # all domains this extractor handles (lowercase, no www.)

def extract(url: str) -> str | None:
    """
    Given a hoster page URL, return the direct media URL (.m3u8 or .mp4).
    Return None if extraction fails for any reason.
    """
    ...
```

### Return value

- Return the direct media URL as a plain string.
- Prefer `.m3u8` over `.mp4` when both are available — the download manager handles both.
- Return `None` on any failure — do not raise exceptions.

---

## Step 3 — Implementation rules

- Use `requests` for HTTP and `re` for regex patterns. Add `BeautifulSoup` only if needed.
- Always pass a browser-like `User-Agent` header:
  `"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"`
- Set `timeout=15` on all requests.
- If decoding is non-obvious (e.g., base64 + string reverse), add a single inline comment
  explaining the transform. No multi-line explanations.
- Keep the module self-contained — no imports from other modules in this project.
- If the hoster returns a redirect to a CDN URL, follow it and return the final URL.

---

## Example skeleton — JavaScript variable

```python
import re
import requests

DOMAINS = ["example.com", "example.net"]

_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def extract(url: str) -> str | None:
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()

        # direct <source> tag
        m = re.search(r'<source[^>]+src=["\']([^"\']+\.m3u8[^"\']*)["\']', resp.text)
        if m:
            return m.group(1)

        # JS variable  →  var hls = "https://...";
        m = re.search(r'var\s+hls\s*=\s*["\']([^"\']+)["\']', resp.text)
        if m:
            return m.group(1)

        return None
    except Exception:
        return None
```

## Example skeleton — base64-obfuscated URL

```python
import base64
import re
import requests

DOMAINS = ["obscured.tv"]

_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def extract(url: str) -> str | None:
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()

        m = re.search(r'atob\(["\']([A-Za-z0-9+/=]+)["\']', resp.text)
        if not m:
            return None
        # base64 encoded, then reversed
        decoded = base64.b64decode(m.group(1)).decode()[::-1]
        return decoded if decoded.startswith("http") else None
    except Exception:
        return None
```

## Example skeleton — XHR/API endpoint

```python
import re
import requests

DOMAINS = ["streamapi.io"]

_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def extract(url: str) -> str | None:
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()

        # extract video ID from page URL or HTML
        m = re.search(r'/e/([A-Za-z0-9]+)', url)
        if not m:
            return None
        video_id = m.group(1)

        api_resp = requests.get(
            f"https://streamapi.io/api/source/{video_id}",
            headers={**_HEADERS, "Referer": url},
            timeout=15,
        )
        data = api_resp.json()
        return data.get("data", {}).get("file")
    except Exception:
        return None
```
