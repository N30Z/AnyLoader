"""
sto_resolve.py — resolves s.to /r?t=... redirect URLs via camoufox.

Two resolution paths, depending on how the server responds:

Fast path (server trusts browser session):
  The episode page loads, the player-iframe auto-submits the /r form, and
  the server returns a 302 redirect directly to the hoster URL. The iframe
  navigates to the hoster without any user interaction.

Turnstile path (server challenges browser):
  The episode page shows a "Verify you are human" Cloudflare Turnstile modal.
  We click the checkbox, wait for the cf-turnstile-response token, submit the
  form, and wait for the iframe to navigate to the hoster URL.

camoufox (patched Firefox) passes DDoS-Guard's JS fingerprinting.
headless=False is used so the Turnstile checkbox renders and can be clicked.
On headless servers (no DISPLAY), core/virtual_display.py starts a private
Xvfb instance so Camoufox still has a real X server to attach to.

Concurrency model
-----------------
Each download runs in its own OS thread. Playwright's sync_api pins its
internal event loop to the thread that created the browser; calling it from
a different thread raises "Cannot switch to a different thread". To prevent
this, ALL browser work is submitted to a single-thread ThreadPoolExecutor
(_browser_executor). Download threads queue here and block until their turn.

When a caller's turn comes, it first retries the HTTP fast path — a previous
browser resolve may have already synced valid DDoS-Guard cookies into the
shared session, making the browser unnecessary for the queued call.
"""

from __future__ import annotations

import asyncio
import atexit
import concurrent.futures
import logging
import random
import time
from urllib.parse import parse_qs, urlparse

logger = logging.getLogger(__name__)

TARGET_DOMAIN = "s.to"
BASE_URL = f"https://{TARGET_DOMAIN}"

_PHASE1_WAIT_MS = 15_000   # wait for fast-path or modal (ms)
_TURNSTILE_INIT_MS = 5_000  # wait for Turnstile to render after modal (ms)
_TURNSTILE_TOKEN_MS = 20_000  # wait for cf-turnstile-response (ms)
_HOSTER_NAV_MS = 45_000    # wait for iframe to navigate after form submit (ms)

_browser = None
_camoufox_ctx = None

# Single-thread executor for all Playwright operations.
# max_workers=1 guarantees every browser call runs in the same OS thread,
# which satisfies Playwright's sync_api threading requirement. Callers that
# arrive while a browser resolve is in progress are queued automatically.
_browser_executor = concurrent.futures.ThreadPoolExecutor(
    max_workers=1, thread_name_prefix="sto-browser"
)


def _clear_stray_running_loop() -> None:
    """Clear a stale asyncio "running loop" flag on this thread, if present.

    Playwright's sync API refuses to start if `asyncio.get_running_loop()`
    succeeds on the calling thread. The dedicated `_browser_executor` worker
    thread can end up with this flag still set from a previous Playwright
    connection's greenlet-based dispatcher, even though no loop is actually
    running here. Clearing it mirrors the workaround used by nest_asyncio.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return
    asyncio.events._set_running_loop(None)


def _ensure_browser() -> None:
    global _browser, _camoufox_ctx
    if _browser is not None:
        try:
            if _browser.is_connected():
                return
        except Exception:
            pass
        logger.warning("[sto_resolve] Cached browser/driver is dead — restarting")
        _shutdown()
    from camoufox.sync_api import Camoufox

    from core.virtual_display import ensure_virtual_display

    _clear_stray_running_loop()
    ensure_virtual_display()
    logger.info("[sto_resolve] Starting camoufox (headless=False for Turnstile) ...")
    _camoufox_ctx = Camoufox(headless=False)
    _browser = _camoufox_ctx.__enter__()
    atexit.register(_shutdown)
    logger.info("[sto_resolve] camoufox ready")


def _shutdown() -> None:
    global _browser, _camoufox_ctx
    try:
        if _camoufox_ctx:
            _camoufox_ctx.__exit__(None, None, None)
    except Exception:
        pass
    _browser = None
    _camoufox_ctx = None


# Playwright's Firefox driver runs as a separate Node.js process; an uncaught
# JS error on a page can crash that process outright (seen in the wild as a
# Playwright-internal TypeError in coreBundle.js). Once it's dead, every call
# against the cached _browser fails with one of these driver/connection
# errors — detect them so _ensure_browser() relaunches instead of reusing a
# browser handle that no longer has a process behind it.
_DRIVER_DEAD_MARKERS = (
    "connection closed",
    "target page, context or browser has been closed",
    "browser has been closed",
    "target closed",
)


def _is_driver_dead_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(marker in msg for marker in _DRIVER_DEAD_MARKERS)


def _session_cookies(session, domain: str = TARGET_DOMAIN) -> list[dict]:
    if session is None:
        return []
    try:
        return [
            {"name": name, "value": str(value), "domain": domain, "path": "/"}
            for name, value in session.cookies.items()
        ]
    except Exception:
        return []


def _sync_browser_cookies(ctx, session, origin: str = BASE_URL) -> None:
    """Copy DDoS-Guard cookies from the browser context back into the curl_cffi session."""
    if session is None:
        return
    try:
        for cookie in ctx.cookies(origin):
            name = cookie.get("name", "")
            if name.startswith("__ddg") or name in ("PHPSESSID", "laravel_session"):
                session.cookies.set(name, cookie["value"])
                logger.debug("[sto_resolve] Synced cookie %s to curl_cffi session", name)
    except Exception as exc:
        logger.debug("[sto_resolve] Cookie sync failed: %s", exc)


def _extract_t_param(play_url: str) -> str:
    full = play_url if play_url.startswith("http") else BASE_URL + play_url
    params = parse_qs(urlparse(full).query)
    tokens = params.get("t", [])
    return tokens[0] if tokens else ""


# Hosts sharing this redirect-stub shape (path == "/r", a `t` query token) —
# s.to itself, its known mirrors, and aniworld.to, which runs on the exact
# same backend platform (same markup, same /r?t=... stub, same player-iframe).
# Keyed explicitly here rather than guessed from the path alone, so an
# unrelated site's own "/r" route is never misidentified as this flow.
_REDIRECT_STUB_HOSTS = {"s.to", "serienstream.to", "serienstream.cx", "186.2.175.5", "aniworld.to"}


def is_redirect_stub(url: str) -> bool:
    """True if url is a /r?t=... redirect stub on a known s.to-platform host."""
    if not url or "?t=" not in url:
        return False
    parsed = urlparse(url)
    if parsed.path != "/r":
        return False
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host in _REDIRECT_STUB_HOSTS


def resolve_redirect(play_url: str, episode_url: str | None = None) -> str:
    """
    Resolve a /r?t=... stub, picking the right curl_cffi session (for
    DDoS-Guard cookie reuse) for whichever s.to-platform host play_url
    actually lives on — s.to/mirrors use sites.s_to's session, aniworld.to
    uses sites.aniworld's.
    """
    full = play_url if play_url.startswith("http") else BASE_URL + play_url
    host = (urlparse(full).hostname or "").lower()
    if "aniworld" in host:
        from sites import aniworld as _mod
    else:
        from sites import s_to as _mod
    return resolve_link(play_url, session=_mod._session, episode_url=episode_url)


# s.to has known mirror domains (serienstream.to/.cx, a bare IP) that a play_url
# may live on — third-party hosts that always indicate a blocked/challenge
# redirect regardless of which mirror is active.
_BLOCKED_THIRD_PARTY_HOSTS = {"cloudflare.com", "challenges.cloudflare.com"}

def _try_http_resolve(play_url: str, session) -> str | None:
    """
    Fast path: follow the /r?t=... redirect with the existing curl_cffi session.
    Returns the hoster URL if the session cookies are still trusted by DDoS-Guard
    (i.e. the server issues a plain 302 to the hoster), or None if a challenge
    page was returned instead.
    """
    if session is None:
        return None
    full = play_url if play_url.startswith("http") else BASE_URL + play_url
    own_host = urlparse(full).hostname or ""
    try:
        resp = session.get(full, timeout=10, allow_redirects=True)
        final = resp.url
        host = urlparse(final).hostname or ""
        if (
            host == own_host
            or (own_host and host.endswith(f".{own_host}"))
            or host in _BLOCKED_THIRD_PARTY_HOSTS
        ):
            logger.debug("[sto_resolve] HTTP fast-path blocked (landed on %s)", host)
            return None
        # Sanity-check: challenge pages are HTML; a real hoster embed is also HTML,
        # so check the content for cloudflare/ddos-guard fingerprints instead.
        ct = resp.headers.get("content-type", "")
        if "text/html" in ct:
            body_snip = resp.text[:2048].lower()
            if any(kw in body_snip for kw in ("ddos-guard", "cf-turnstile", "cloudflare", "checking your browser")):
                logger.debug("[sto_resolve] HTTP fast-path got challenge page")
                return None
        logger.debug("[sto_resolve] HTTP fast-path succeeded → %s", final)
        return final
    except Exception as exc:
        logger.debug("[sto_resolve] HTTP fast-path error: %s", exc)
        return None


def resolve_link(play_url: str, session=None, episode_url: str | None = None) -> str:
    """
    Resolve a s.to /r?t=... URL to the actual hoster URL.

    Parameters
    ----------
    play_url : str
        The /r?t=... URL from the episode page (relative or absolute).
    session : curl_cffi.requests.Session, optional
        Active s.to session — its __ddg*_ cookies seed the browser context.
    episode_url : str, optional
        The episode page URL. Required for the player-iframe to be present
        and trigger the resolution flow.

    Returns
    -------
    str
        Resolved hoster URL, e.g. "https://voe.sx/e/l3upr1xmo8lu".
        Raises RuntimeError on failure.
    """
    t_param = _extract_t_param(play_url)
    if not t_param:
        raise ValueError(f"[sto_resolve] No t= parameter in play_url: {play_url!r}")

    # Fast path: try a plain HTTP redirect follow with the existing curl_cffi session.
    # When DDoS-Guard trusts the session this returns a 302 immediately (~200ms).
    fast = _try_http_resolve(play_url, session)
    if fast:
        return fast

    # play_url may be on s.to or one of its mirrors — derive the origin to use
    # for the browser flow (homepage visit, cookie domain) from it directly,
    # rather than assuming the primary s.to domain.
    full_play_url = play_url if play_url.startswith("http") else BASE_URL + play_url
    parsed_play = urlparse(full_play_url)
    play_origin = f"{parsed_play.scheme}://{parsed_play.netloc}"

    # Fast path blocked — submit to dedicated browser thread.
    # Concurrent callers queue here; when their turn arrives they retry the
    # fast path first (a previous resolve may have already synced cookies).
    logger.debug("[sto_resolve] Fast path blocked — queuing for browser resolve")
    future = _browser_executor.submit(
        _browser_resolve, play_url, session, episode_url or play_origin, play_origin
    )
    return future.result()


def _browser_resolve(play_url: str, session, load_url: str, play_origin: str = BASE_URL) -> str:
    """
    Runs in the dedicated browser thread (single-thread executor).

    Called after the HTTP fast path fails.  May run immediately or after
    waiting while a previous browser resolve was in progress.  Always retries
    the fast path first before launching the full browser session.

    play_origin is the scheme+netloc play_url actually lives on (s.to or one
    of its mirrors) — DDoS-Guard/Turnstile cookies are issued per-domain, so
    the homepage visit and cookie injection/sync must target that same origin.
    """
    # Retry fast path — the browser resolve that ran just before us may have
    # synced valid DDoS-Guard cookies into the shared session already.
    fast = _try_http_resolve(play_url, session)
    if fast:
        logger.debug("[sto_resolve] Fast path succeeded after queue wait")
        return fast

    t_param = _extract_t_param(play_url)
    play_host = urlparse(play_origin).hostname or TARGET_DOMAIN
    cookies = _session_cookies(session, domain=play_host)

    _ensure_browser()
    try:
        ctx = _browser.new_context(viewport={"width": 1280, "height": 720})
    except Exception as exc:
        if _is_driver_dead_error(exc):
            logger.warning("[sto_resolve] Browser driver crashed creating context — will restart on next call")
            _shutdown()
        raise

    if cookies:
        ctx.add_cookies(cookies)
        logger.debug("[sto_resolve] Injected %d cookies from session", len(cookies))

    page = ctx.new_page()
    hoster_url: str | None = None

    def _on_framenavigated(frame):
        nonlocal hoster_url
        if frame.name != "player-iframe":
            return
        url = frame.url
        if (
            play_host not in url
            and "cloudflare.com" not in url
            and url.startswith("http")
            and hoster_url is None
        ):
            hoster_url = url
            logger.debug("[sto_resolve] player-iframe → %s", url)

    page.on("framenavigated", _on_framenavigated)

    try:
        # Visit homepage to satisfy DDoS-Guard JS challenge
        logger.debug("[sto_resolve] Visiting homepage ...")
        try:
            page.goto(play_origin, wait_until="domcontentloaded", timeout=30_000)
        except Exception:
            pass

        # Sync cookies earned from DDoS-Guard challenge back to curl_cffi session
        # so future calls can use the HTTP fast path instead of Camoufox.
        _sync_browser_cookies(ctx, session, origin=play_origin)

        # Load episode page — player-iframe fires frameBridge → modal or auto-submit
        logger.debug("[sto_resolve] Loading episode page: %s", load_url)
        try:
            page.goto(load_url, wait_until="domcontentloaded", timeout=30_000)
        except Exception:
            pass

        # Phase 1: wait up to 15s for EITHER:
        #   (a) fast path — player-iframe navigates directly to hoster URL, OR
        #   (b) Turnstile modal appears
        modal_appeared = False
        elapsed_ms = 0
        step_ms = 500
        while elapsed_ms < _PHASE1_WAIT_MS:
            page.wait_for_timeout(step_ms)
            elapsed_ms += step_ms

            if hoster_url is not None:
                logger.debug("[sto_resolve] Fast path: hoster URL captured without Turnstile")
                return hoster_url

            if page.is_visible("#playerPrepareModal.show"):
                modal_appeared = True
                logger.debug("[sto_resolve] Turnstile modal appeared (%dms)", elapsed_ms)
                break

        if hoster_url is not None:
            return hoster_url

        if not modal_appeared:
            ts = int(time.time())
            try:
                page.screenshot(path=f"debug_sto_{ts}.png", full_page=True)
            except Exception:
                pass
            raise RuntimeError(
                "[sto_resolve] Neither fast-path resolution nor Turnstile modal "
                f"appeared within {_PHASE1_WAIT_MS // 1000}s. episode_url={load_url!r}"
            )

        # Inject our specific t token into the form
        try:
            page.eval_on_selector(
                "#player-prepare-token",
                f"el => el.value = {t_param!r}",
            )
            logger.debug("[sto_resolve] Injected t token into form")
        except Exception as exc:
            logger.warning("[sto_resolve] Could not inject t token: %s", exc)

        # Wait for the Turnstile widget to fully render (checkbox appears)
        logger.debug("[sto_resolve] Waiting %dms for Turnstile widget ...", _TURNSTILE_INIT_MS)
        page.wait_for_timeout(_TURNSTILE_INIT_MS)

        if hoster_url is not None:
            return hoster_url

        # Click the Turnstile checkbox. CF renders the widget inside a sandboxed
        # iframe; the actual checkbox is on the LEFT side of that iframe (~24px
        # from its left edge), not at the center of the outer container div.
        #
        # Strategy A: find the CF frame by URL via page.frames — this is more
        # reliable than a DOM selector because the src attr may not be set yet.
        # Strategy B: DOM locator with an explicit wait.
        # Fallback: outer container, but click its LEFT edge, not center.
        try:
            iframe_bb = None

            # Strategy A: search all page frames by URL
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

            # Strategy B: DOM locator with explicit wait
            if not (iframe_bb and iframe_bb["width"] > 0):
                try:
                    loc = page.locator(
                        "#player-prepare-turnstile iframe,"
                        " iframe[src*='challenges.cloudflare.com']"
                    ).first
                    loc.wait_for(state="attached", timeout=3_000)
                    iframe_bb = loc.bounding_box()
                except Exception:
                    pass

            if iframe_bb and iframe_bb["width"] > 0 and iframe_bb["height"] > 0:
                # Checkbox is ~24px from the left edge of the widget
                checkbox_x = iframe_bb["x"] + min(24, iframe_bb["width"] * 0.1)
                checkbox_y = iframe_bb["y"] + iframe_bb["height"] / 2
                # Human-like: drift mouse toward the widget before clicking
                page.mouse.move(
                    iframe_bb["x"] + iframe_bb["width"] / 2,
                    iframe_bb["y"] + iframe_bb["height"] / 2,
                )
                page.wait_for_timeout(200 + random.randint(0, 150))
                page.mouse.move(checkbox_x, checkbox_y)
                page.wait_for_timeout(80 + random.randint(0, 70))
                logger.debug(
                    "[sto_resolve] Clicking Turnstile checkbox at (%.0f, %.0f)",
                    checkbox_x,
                    checkbox_y,
                )
                page.mouse.click(checkbox_x, checkbox_y)
            else:
                # Fallback: use the container div but click its LEFT edge (~24px
                # in) where the checkbox lives — NOT the center of the container.
                container_bb = page.locator("#player-prepare-turnstile").bounding_box()
                if container_bb and container_bb["width"] > 0 and container_bb["height"] > 0:
                    cx = container_bb["x"] + 24
                    cy = container_bb["y"] + container_bb["height"] / 2
                    logger.debug(
                        "[sto_resolve] Clicking Turnstile (container left) at (%.0f, %.0f)",
                        cx, cy,
                    )
                    page.mouse.click(cx, cy)
                else:
                    logger.warning(
                        "[sto_resolve] Turnstile widget has zero bbox: %s", container_bb
                    )
                    page.click("#player-prepare-turnstile", force=True)
        except Exception as exc:
            logger.warning("[sto_resolve] Could not click Turnstile: %s", exc)

        # Wait for the cf-turnstile-response token.
        # If no token arrives within 5 s the first click likely fired before
        # the widget's internal JS finished initializing — retry once.
        cf_val = ""
        elapsed_ms = 0
        _mid_screenshot_taken = False
        _click_retried = False
        while elapsed_ms < _TURNSTILE_TOKEN_MS and not cf_val:
            page.wait_for_timeout(500)
            elapsed_ms += 500
            if hoster_url is not None:
                return hoster_url
            try:
                cf_val = page.eval_on_selector(
                    "#player-prepare-form input[name='cf-turnstile-response']",
                    "el => el.value",
                )
            except Exception:
                pass
            # One retry at 5 s — re-locate the iframe so stale coordinates
            # from a layout shift don't cause the click to miss again.
            if not _click_retried and elapsed_ms >= 5_000 and not cf_val:
                _click_retried = True
                try:
                    retry_bb = None
                    for frame in page.frames:
                        if "challenges.cloudflare.com" in frame.url:
                            try:
                                elem = frame.frame_element()
                                bb = elem.bounding_box()
                                if bb and bb["width"] > 0:
                                    retry_bb = bb
                                    break
                            except Exception:
                                pass
                    if retry_bb:
                        rx = retry_bb["x"] + min(24, retry_bb["width"] * 0.1)
                        ry = retry_bb["y"] + retry_bb["height"] / 2
                        page.mouse.move(rx + 8, ry - 4)
                        page.wait_for_timeout(100 + random.randint(0, 80))
                        page.mouse.move(rx, ry)
                        page.wait_for_timeout(60 + random.randint(0, 40))
                        logger.debug(
                            "[sto_resolve] Retry Turnstile click at (%.0f, %.0f)", rx, ry
                        )
                        page.mouse.click(rx, ry)
                except Exception as exc:
                    logger.debug("[sto_resolve] Retry click failed: %s", exc)
            # Capture a mid-wait screenshot to debug whether the click landed
            if not _mid_screenshot_taken and elapsed_ms >= _TURNSTILE_TOKEN_MS // 2:
                _mid_screenshot_taken = True
                try:
                    ts = int(time.time())
                    page.screenshot(path=f"debug_sto_turnstile_{ts}.png")
                    logger.debug(
                        "[sto_resolve] Mid-wait screenshot: debug_sto_turnstile_%d.png", ts
                    )
                except Exception:
                    pass

        if cf_val:
            logger.debug("[sto_resolve] Turnstile token obtained")
        else:
            logger.warning("[sto_resolve] Turnstile token not received — submitting anyway")

        # Submit the form
        try:
            page.click("#player-prepare-form button[type='submit']")
            logger.debug("[sto_resolve] Form submitted")
        except Exception as exc:
            raise RuntimeError(f"[sto_resolve] Could not click submit: {exc}") from exc

        # Wait for the iframe to navigate to the hoster URL
        elapsed_ms = 0
        while elapsed_ms < _HOSTER_NAV_MS and hoster_url is None:
            page.wait_for_timeout(500)
            elapsed_ms += 500

        if hoster_url is None:
            ts = int(time.time())
            try:
                page.screenshot(path=f"debug_sto_{ts}.png", full_page=True)
                logger.warning("[sto_resolve] Screenshot saved: debug_sto_%d.png", ts)
            except Exception:
                pass
            raise RuntimeError(
                f"[sto_resolve] Hoster URL not captured after form submit. "
                f"play_url={play_url!r}"
            )

        logger.debug("[sto_resolve] %s → %s", play_url[:60], hoster_url)
        return hoster_url

    except Exception as exc:
        if _is_driver_dead_error(exc):
            logger.warning("[sto_resolve] Browser driver crashed mid-resolve — will restart on next call")
            _shutdown()
        raise
    finally:
        try:
            ctx.close()
        except Exception:
            pass


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.DEBUG)
    if len(sys.argv) >= 3:
        url, ep = sys.argv[1], sys.argv[2]
    elif len(sys.argv) == 2:
        url, ep = sys.argv[1], None
    else:
        url = input("play_url: ").strip()
        ep = input("episode_url (optional): ").strip() or None
    print("Resolved:", resolve_link(url, episode_url=ep))
