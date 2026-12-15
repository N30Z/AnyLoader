"""
moflix_resolve.py — resolves moflix-stream.xyz's Cloudflare-gated search API
via camoufox.

Of moflix-stream.xyz's API routes, only /api/v1/search/{query}?loader=
searchPage sits behind an actual Cloudflare JS challenge ("Just a moment...",
cf-mitigated: challenge) — the title/episode detail routes answer a plain
curl_cffi request normally. Syncing the challenge's cf_clearance cookie into
a curl_cffi session does not work (verified by testing): Cloudflare ties it
to the issuing browser's TLS/JS fingerprint, so every search call has to run
its own fetch() inside the browser.

We keep one camoufox browser/context/page alive across calls instead of
relaunching per search: the first call pays for a homepage visit (which
clears the JS challenge and mints a cf_clearance cookie for the context),
and later calls reuse those cookies via a same-origin in-page fetch(), which
is cheap. If the cached page/cookies go stale we revisit the homepage once
and retry.
"""

from __future__ import annotations

import atexit
import concurrent.futures
import json
import logging

logger = logging.getLogger(__name__)

BASE_URL = "https://moflix-stream.xyz"

_PAGE_LOAD_MS = 20_000
_HOME_SETTLE_MS = 1_500

_CHALLENGE_MARKERS = ("Just a moment", "challenges.cloudflare.com")

_browser = None
_camoufox_ctx = None
_page = None

# Single-thread executor — Playwright's sync_api pins its event loop to the
# thread that created the browser context (see sites/sto_resolve.py for the
# full rationale). All browser work funnels through here.
_browser_executor = concurrent.futures.ThreadPoolExecutor(
    max_workers=1, thread_name_prefix="moflix-browser"
)


def _ensure_browser() -> None:
    global _browser, _camoufox_ctx
    if _browser is not None:
        try:
            if _browser.is_connected():
                return
        except Exception:
            pass
        logger.warning("[moflix_resolve] Cached browser is dead — restarting")
        _shutdown()
    from camoufox.sync_api import Camoufox

    from core.virtual_display import ensure_virtual_display

    ensure_virtual_display()
    logger.info("[moflix_resolve] Starting camoufox (headless=False) ...")
    _camoufox_ctx = Camoufox(headless=False)
    _browser = _camoufox_ctx.__enter__()
    atexit.register(_shutdown)
    logger.info("[moflix_resolve] camoufox ready")


def _shutdown() -> None:
    global _browser, _camoufox_ctx, _page
    try:
        if _camoufox_ctx:
            _camoufox_ctx.__exit__(None, None, None)
    except Exception:
        pass
    _browser = None
    _camoufox_ctx = None
    _page = None


def _ensure_page():
    """Returns the shared warmed-up page, creating/refreshing it if needed."""
    global _page
    _ensure_browser()
    if _page is not None:
        try:
            _page.title()
            return _page
        except Exception:
            _page = None

    ctx = _browser.new_context(viewport={"width": 1280, "height": 720})
    page = ctx.new_page()
    logger.debug("[moflix_resolve] Visiting homepage to clear JS challenge ...")
    try:
        page.goto(BASE_URL, wait_until="domcontentloaded", timeout=_PAGE_LOAD_MS)
    except Exception as exc:
        logger.debug("[moflix_resolve] Homepage visit error: %s", exc)
    page.wait_for_timeout(_HOME_SETTLE_MS)
    _page = page
    return _page


def fetch_json(url: str):
    """
    Fetches `url` (a moflix-stream.xyz API path) via an in-page fetch() in
    the shared browser context and returns the parsed JSON body, or None on
    failure. Submitted to the single-thread browser executor.
    """
    future = _browser_executor.submit(_fetch_json, url)
    try:
        return future.result()
    except Exception as exc:
        logger.warning("[moflix_resolve] fetch_json failed for %s: %s", url, exc)
        return None


def _fetch_json(url: str, _retried: bool = False):
    global _page
    page = _ensure_page()
    try:
        result = page.evaluate(
            """
            async (url) => {
                const res = await fetch(url, {
                    headers: { "Accept": "application/json" },
                    credentials: "include",
                });
                const text = await res.text();
                return { status: res.status, text };
            }
            """,
            url,
        )
    except Exception as exc:
        logger.debug("[moflix_resolve] In-page fetch errored: %s", exc)
        _page = None
        if not _retried:
            return _fetch_json(url, _retried=True)
        return None

    status = result.get("status")
    text = result.get("text", "")
    if status != 200 or any(marker in text for marker in _CHALLENGE_MARKERS):
        if not _retried:
            logger.debug(
                "[moflix_resolve] Challenge/non-200 (status=%s) — refreshing page and retrying",
                status,
            )
            _page = None
            return _fetch_json(url, _retried=True)
        logger.warning("[moflix_resolve] fetch_json still failing after retry: status=%s", status)
        return None

    try:
        return json.loads(text)
    except Exception as exc:
        logger.warning("[moflix_resolve] Could not parse JSON from %s: %s", url, exc)
        return None


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.DEBUG)
    target = sys.argv[1] if len(sys.argv) > 1 else input("api url: ").strip()
    print(fetch_json(target))
