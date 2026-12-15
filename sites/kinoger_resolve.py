"""
kinoger_resolve.py — resolves kinoger.com's search endpoint, which is gated
behind a Cloudflare Turnstile "Just a moment..." challenge, via camoufox.

Only the search endpoint (/index.php?do=search&...) is challenged — detail
and episode pages (/stream/...) answer plain curl_cffi requests with 200,
so sites/kinoger.py only reaches into this module for search().

Live probing established two things:
  1. The challenge does NOT auto-clear with a plain wait — the Turnstile
     widget iframe stayed rendered for 8+ seconds with no navigation away.
     The checkbox must be clicked, same as sites/sto_resolve.py and
     extractors/playmogo_resolve.py.
  2. Navigating straight to the search URL after solving the challenge
     lands on an near-empty "Website-Suche" stub page, not real results —
     the search action itself only returns the actual results HTML to a
     POST matching DataLifeEngine's `do=search&subaction=search&story=...`
     shape. Replaying that POST (even with the earned cf_clearance cookie)
     through curl_cffi 403s regardless of TLS impersonation target — the
     cookie appears bound to the exact browser fingerprint. So the POST is
     issued as an in-page `fetch()` from JS instead, which naturally carries
     that fingerprint, and its response text is returned directly.

A single persistent browser context (not a fresh one per call) is reused
across searches so the earned cf_clearance cookie — and with it, the
Turnstile solve — survives for the life of the process instead of being
redone on every search.

camoufox + headless=False are required for the same fingerprinting reasons
as s.to/playmogo. On headless Linux servers core/virtual_display.py
provides a real (non-1x1) Xvfb display for it.
"""

from __future__ import annotations

import atexit
import concurrent.futures
import logging
import random
from urllib.parse import quote

logger = logging.getLogger(__name__)

TARGET_DOMAIN = "kinoger.com"
BASE_URL = f"https://{TARGET_DOMAIN}"

_PAGE_LOAD_MS = 20_000
_WIDGET_RENDER_MS = 4_000
_CLEAR_WAIT_MS = 20_000

_browser = None
_camoufox_ctx = None
_page_ctx = None  # persistent context — keeps the earned cf_clearance cookie across calls

# Single-thread executor — Playwright's sync_api pins its event loop to the
# thread that created the browser context (see sites/sto_resolve.py for the
# full rationale). All browser work funnels through here.
_browser_executor = concurrent.futures.ThreadPoolExecutor(
    max_workers=1, thread_name_prefix="kinoger-browser"
)


def _ensure_browser() -> None:
    global _browser, _camoufox_ctx, _page_ctx
    if _browser is not None:
        try:
            if _browser.is_connected():
                if _page_ctx is None:
                    _page_ctx = _browser.new_context(viewport={"width": 1280, "height": 720})
                return
        except Exception:
            pass
        logger.warning("[kinoger_resolve] Cached browser/driver is dead — restarting")
        _shutdown()
    from camoufox.sync_api import Camoufox

    from core.virtual_display import ensure_virtual_display

    ensure_virtual_display()
    logger.info("[kinoger_resolve] Starting camoufox (headless=False for Turnstile) ...")
    _camoufox_ctx = Camoufox(headless=False)
    _browser = _camoufox_ctx.__enter__()
    _page_ctx = _browser.new_context(viewport={"width": 1280, "height": 720})
    atexit.register(_shutdown)
    logger.info("[kinoger_resolve] camoufox ready")


def _shutdown() -> None:
    global _browser, _camoufox_ctx, _page_ctx
    try:
        if _camoufox_ctx:
            _camoufox_ctx.__exit__(None, None, None)
    except Exception:
        pass
    _browser = None
    _camoufox_ctx = None
    _page_ctx = None


_DRIVER_DEAD_MARKERS = (
    "connection closed",
    "target page, context or browser has been closed",
    "browser has been closed",
    "target closed",
)


def _is_driver_dead_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(marker in msg for marker in _DRIVER_DEAD_MARKERS)


def _safe_title(page) -> str:
    try:
        return page.title()
    except Exception:
        return ""


def _click_turnstile_checkbox(page) -> None:
    """Same proven approach as sites/sto_resolve.py / extractors/playmogo_resolve.py."""
    iframe_bb = None
    try:
        for frame in page.frames:
            if "challenges.cloudflare.com" in frame.url:
                try:
                    elem = frame.frame_element()
                    bb = elem.bounding_box()
                    if bb and bb["width"] > 0:
                        iframe_bb = bb
                        break
                except Exception:
                    pass
    except Exception:
        pass

    if not (iframe_bb and iframe_bb["width"] > 0):
        try:
            loc = page.locator("iframe[src*='challenges.cloudflare.com']").first
            loc.wait_for(state="attached", timeout=3_000)
            iframe_bb = loc.bounding_box()
        except Exception:
            pass

    if not (iframe_bb and iframe_bb["width"] > 0 and iframe_bb["height"] > 0):
        logger.warning("[kinoger_resolve] Could not locate Turnstile iframe to click")
        return

    checkbox_x = iframe_bb["x"] + min(24, iframe_bb["width"] * 0.1)
    checkbox_y = iframe_bb["y"] + iframe_bb["height"] / 2

    page.mouse.move(
        iframe_bb["x"] + iframe_bb["width"] / 2,
        iframe_bb["y"] + iframe_bb["height"] / 2,
    )
    page.wait_for_timeout(200 + random.randint(0, 150))
    page.mouse.move(checkbox_x, checkbox_y)
    page.wait_for_timeout(80 + random.randint(0, 70))
    logger.debug(
        "[kinoger_resolve] Clicking Turnstile checkbox at (%.0f, %.0f)",
        checkbox_x, checkbox_y,
    )
    page.mouse.click(checkbox_x, checkbox_y)


def resolve_search(query: str) -> str | None:
    """
    Runs a kinoger.com search for `query` through camoufox and returns the
    resulting search-results page HTML (the same markup sites/kinoger.py's
    search() already knows how to parse), or None on failure.
    """
    future = _browser_executor.submit(_browser_resolve_search, query)
    try:
        return future.result()
    except Exception as exc:
        logger.warning("[kinoger_resolve] resolve_search failed for %r: %s", query, exc)
        return None


def _browser_resolve_search(query: str) -> str | None:
    _ensure_browser()
    page = _page_ctx.new_page()
    try:
        url = f"{BASE_URL}/index.php?do=search&story={quote(query)}&subaction=search"
        logger.debug("[kinoger_resolve] Loading: %s", url)
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=_PAGE_LOAD_MS)
        except Exception:
            pass

        # Give the Turnstile widget time to render before trying to click it.
        # Skipped entirely on later calls once cf_clearance is already valid
        # for this persistent context — the page loads straight through.
        page.wait_for_timeout(_WIDGET_RENDER_MS)

        if _safe_title(page) == "Just a moment...":
            _click_turnstile_checkbox(page)

            elapsed_ms = 0
            while _safe_title(page) == "Just a moment..." and elapsed_ms < _CLEAR_WAIT_MS:
                page.wait_for_timeout(1_000)
                elapsed_ms += 1_000

            if _safe_title(page) == "Just a moment...":
                logger.warning("[kinoger_resolve] Challenge did not clear for %r", query)
                return None

            # Let the post-Turnstile reload settle before issuing the fetch.
            page.wait_for_timeout(1_000)

        # The actual search results only come back from a POST matching
        # DataLifeEngine's search action — issued in-page so it carries the
        # browser's own fingerprint/cookies rather than curl_cffi's.
        body = f"do=search&subaction=search&story={quote(query)}"
        html = page.evaluate(
            """(body) => fetch('/index.php?do=search', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: body
            }).then(r => r.text())""",
            body,
        )
        return html
    except Exception as exc:
        if _is_driver_dead_error(exc):
            logger.warning("[kinoger_resolve] Browser driver crashed mid-resolve — will restart on next call")
            _shutdown()
        raise
    finally:
        try:
            page.close()
        except Exception:
            pass


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.DEBUG)
    q = sys.argv[1] if len(sys.argv) > 1 else input("query: ").strip()
    result = resolve_search(q)
    print("Got HTML" if result else "Failed", f"({len(result) if result else 0} bytes)")
