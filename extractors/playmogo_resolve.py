"""
playmogo_resolve.py — resolves playmogo.com (DoodStream-whitelabel) embed pages
that are gated behind a Cloudflare Turnstile challenge, via camoufox.

playmogo.com serves a "DoodStream.com"-branded embed whose video element is
hidden behind a play button (`.captcha_l`). Clicking it calls the page's own
`loadCaptcha()`, which renders a Cloudflare Turnstile widget into
`#turnstile-container` with sitekey `0x4AAAAAACFq32tMjwLTJaKk`:

    turnstile.render("#turnstile-container", {
        sitekey: "0x4AAAAAACFq32tMjwLTJaKk",
        size: "flexible",
        callback: function(response) {
            $.get("/dood?op=validate&gc_response=" + response, function(data){
                setTimeout(function(){ location.reload(); }, 500);
            });
        }
    });

Unlike s.to's flow (sites/sto_resolve.py), the page's own JS handles
validation and reload once Turnstile calls back with a token — we only need
to click the checkbox and wait for the reload. The reloaded page then
contains the standard DoodStream `pass_md5`/`token` pair that
extractors/doodstream.py already knows how to turn into a stream URL.

camoufox + headless=False are required for the same reasons as s.to: the
Turnstile checkbox only renders (and can be clicked) in a real browser
context that passes Cloudflare's fingerprinting. On headless servers,
core/virtual_display.py provides a real (non-1x1) Xvfb display for it.
"""

from __future__ import annotations

import atexit
import concurrent.futures
import logging
import random

logger = logging.getLogger(__name__)

_PLAY_BUTTON_SELECTOR = ".captcha_l"
_TURNSTILE_CONTAINER_SELECTOR = "#turnstile-container"

_PAGE_LOAD_MS = 20_000
_WIDGET_RENDER_MS = 6_000
_RELOAD_WAIT_MS = 25_000

_browser = None
_camoufox_ctx = None

# Single-thread executor — Playwright's sync_api pins its event loop to the
# thread that created the browser context (see sites/sto_resolve.py for the
# full rationale). All browser work funnels through here.
_browser_executor = concurrent.futures.ThreadPoolExecutor(
    max_workers=1, thread_name_prefix="playmogo-browser"
)


def _ensure_browser() -> None:
    global _browser, _camoufox_ctx
    if _browser is not None:
        return
    from camoufox.sync_api import Camoufox

    from core.virtual_display import ensure_virtual_display

    ensure_virtual_display()
    logger.info("[playmogo_resolve] Starting camoufox (headless=False for Turnstile) ...")
    _camoufox_ctx = Camoufox(headless=False)
    _browser = _camoufox_ctx.__enter__()
    atexit.register(_shutdown)
    logger.info("[playmogo_resolve] camoufox ready")


def _shutdown() -> None:
    global _browser, _camoufox_ctx
    try:
        if _camoufox_ctx:
            _camoufox_ctx.__exit__(None, None, None)
    except Exception:
        pass
    _browser = None
    _camoufox_ctx = None


def _click_turnstile_checkbox(page) -> None:
    """
    Locate the Cloudflare Turnstile iframe rendered into #turnstile-container
    and click its checkbox (~24px from the left edge of the widget, where the
    actual checkbox sits — not the center of the container).

    Mirrors the proven approach in sites/sto_resolve.py._browser_resolve.
    """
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
            loc = page.locator(
                f"{_TURNSTILE_CONTAINER_SELECTOR} iframe,"
                " iframe[src*='challenges.cloudflare.com']"
            ).first
            loc.wait_for(state="attached", timeout=3_000)
            iframe_bb = loc.bounding_box()
        except Exception:
            pass

    if not (iframe_bb and iframe_bb["width"] > 0 and iframe_bb["height"] > 0):
        logger.warning("[playmogo_resolve] Could not locate Turnstile iframe to click")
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
        "[playmogo_resolve] Clicking Turnstile checkbox at (%.0f, %.0f)",
        checkbox_x, checkbox_y,
    )
    page.mouse.click(checkbox_x, checkbox_y)


def resolve_html(url: str) -> str | None:
    """
    Loads a Turnstile-gated playmogo.com embed URL in a real browser, clicks
    through the play-button → Turnstile → validate → reload flow, and returns
    the HTML of the final (post-challenge) page.

    The caller (extractors/doodstream.py) is responsible for parsing the
    returned HTML with its existing `_PASS_RE`/`_TOKEN_RE` pipeline — the
    reloaded page serves the same DoodStream embed markup as an
    unchallenged session.

    Returns None on any failure (timeouts, missing widget, page never
    reloading with playable markup).
    """
    future = _browser_executor.submit(_browser_resolve_html, url)
    try:
        return future.result()
    except Exception as exc:
        logger.warning("[playmogo_resolve] resolve_html failed for %s: %s", url, exc)
        return None


def _browser_resolve_html(url: str) -> str | None:
    _ensure_browser()
    ctx = _browser.new_context(viewport={"width": 1280, "height": 720})
    page = ctx.new_page()

    try:
        logger.debug("[playmogo_resolve] Loading embed page: %s", url)
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=_PAGE_LOAD_MS)
        except Exception:
            pass

        # Click the play button — its handler calls loadCaptcha(), which
        # renders the Turnstile widget into #turnstile-container.
        try:
            page.click(_PLAY_BUTTON_SELECTOR, timeout=5_000)
            logger.debug("[playmogo_resolve] Clicked play button")
        except Exception as exc:
            logger.debug("[playmogo_resolve] Play button click failed: %s", exc)

        # Give the widget time to render its Cloudflare iframe.
        page.wait_for_timeout(_WIDGET_RENDER_MS)

        _click_turnstile_checkbox(page)

        # The page's own JS callback validates the token server-side and
        # calls location.reload() ~500ms later — we just wait for that
        # navigation (or for the pass_md5 markup to show up directly).
        try:
            page.wait_for_load_state("load", timeout=_RELOAD_WAIT_MS)
        except Exception:
            pass

        elapsed_ms = 0
        html = page.content()
        while "pass_md5" not in html and elapsed_ms < _RELOAD_WAIT_MS:
            page.wait_for_timeout(1_000)
            elapsed_ms += 1_000
            try:
                html = page.content()
            except Exception:
                break

        if "pass_md5" not in html:
            logger.warning(
                "[playmogo_resolve] No pass_md5 markup after Turnstile flow for %s", url
            )
            return None

        return html
    finally:
        ctx.close()


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.DEBUG)
    target = sys.argv[1] if len(sys.argv) > 1 else input("embed url: ").strip()
    result = resolve_html(target)
    print("Got HTML" if result else "Failed", f"({len(result) if result else 0} bytes)")
