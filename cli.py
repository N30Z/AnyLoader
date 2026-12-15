"""
AnyLoader testing CLI

Commands:
  search    <query> [--site NAME]              Search site modules, print results
  links     <url>                              Get hoster links from a content page
  extract   <url>                              Resolve a hoster URL to a direct media URL
  pipe      <url>                              Full pipeline: links → extract (no download)
  download  <url> [--lang LANG] [--dir DIR]   Full pipeline + download with progress
  test-site <query> [--site NAME] [--limit N]  Test search + hoster extraction for one or all sites

Examples:
  python cli.py search "avatar"
  python cli.py search "attack on titan" --site filmpalast.to
  python cli.py links "https://filmpalast.to/stream/avatar-fire-and-ash"
  python cli.py extract "https://voe.sx/xk1zpje8qrnc"
  python cli.py pipe "https://filmpalast.to/stream/avatar-fire-and-ash"
  python cli.py download "https://filmpalast.to/stream/avatar-fire-and-ash"
  python cli.py download "https://filmpalast.to/stream/avatar-fire-and-ash" --lang de-dub --dir ~/Downloads
  python cli.py test-site "avatar" --site filmpalast
  python cli.py test-site "attack on titan"
"""

import argparse
import re
import sys
import concurrent.futures
from urllib.parse import urlparse

import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


# ── helpers ───────────────────────────────────────────────────────────────────

def _hr(char="─", width=60):
    print(char * width)


def _header(text: str):
    _hr()
    print(f"  {text}")
    _hr()


def _fmt_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def _fmt_eta(seconds: int | None) -> str:
    if seconds is None:
        return "ETA  --:--"
    s = max(0, int(seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"ETA  {h}:{m:02d}:{sec:02d}" if h else f"ETA  {m}:{sec:02d}"


# ── commands ──────────────────────────────────────────────────────────────────

def cmd_search(query: str, site: str | None, verbose: bool = False):
    from core.search_manager import search, _safe_search
    from core.module_loader import get_all_site_modules

    modules = get_all_site_modules()
    if not modules:
        print("[!] No site modules loaded. Add .py files to sites/")
        sys.exit(1)

    loaded = [m.NAME for m in modules]
    print(f"[*] Loaded site modules: {', '.join(loaded)}")

    if site:
        needle = site.lower()
        target_modules = [m for m in modules if needle in m.NAME.lower()]
        if not target_modules:
            print(f"[!] No site module matches {site!r}. Loaded: {', '.join(loaded)}")
            sys.exit(1)
    else:
        target_modules = modules

    # ── Show raw per-site results before merging ──────────────────────────────
    _header(f"Raw results per site: {query!r}")
    import concurrent.futures as _cf
    raw_all: list[dict] = []
    with _cf.ThreadPoolExecutor(max_workers=len(target_modules)) as ex:
        future_to_mod = {ex.submit(_safe_search, m, query): m for m in target_modules}
        for fut in _cf.as_completed(future_to_mod):
            mod = future_to_mod[fut]
            site_results = fut.result()
            raw_all.extend(site_results)
            if not site_results:
                print(f"  [{mod.NAME}]  0 results")
            else:
                print(f"  [{mod.NAME}]  {len(site_results)} result(s):")
                for r in site_results:
                    type_tag = "[M]" if r.get("type") == "movie" else "[S]"
                    year = f" ({r['year']})" if r.get("year") else ""
                    print(f"    {type_tag} {r['title']}{year}")
                    print(f"         url: {r.get('url', '?')}")
    print()

    # ── Merged + enriched results ─────────────────────────────────────────────
    _header(f"Merged results: {query!r}")
    from core.search_manager import merge_results
    from core.cover_downloader import enrich_results
    merged = merge_results(raw_all)
    results = enrich_results(merged)

    if not results:
        print("  No results found.")
        return

    for i, r in enumerate(results, 1):
        type_tag = "[M]" if r.get("type") == "movie" else "[S]"
        year = f" ({r['year']})" if r.get("year") else ""
        sources = r.get("sources") or []
        sites_str = ", ".join(s["site"] for s in sources) if sources else r.get("site", "?")
        print(f"  {i:>3}. {type_tag} {r['title']}{year}")
        print(f"       sites  : {sites_str}")
        print(f"       url    : {r.get('url', '?')}")
        if len(sources) > 1:
            for s in sources:
                print(f"         └─ {s['site']}: {s['url']}")
        if r.get("cover"):
            print(f"       cover  : {r['cover']}")
        print()

    print(f"[+] {len(results)} result(s)")


def cmd_links(url: str):
    from core.module_loader import get_site_module_for_url

    site = get_site_module_for_url(url)
    if not site:
        from urllib.parse import urlparse
        print(f"[!] No site module found for domain: {urlparse(url).netloc}")
        print("    Make sure a module with a matching BASE_URL exists in sites/")
        sys.exit(1)

    print(f"[*] Using site module: {site.NAME}")
    _header(f"Links for: {url}")

    links = site.get_links(url)

    if not links:
        print("  No hoster links found.")
        return

    for i, link in enumerate(links, 1):
        lang = link.get("language") or "unknown"
        print(f"  {i:>3}. [{lang}] {link.get('hoster', '?')}")
        print(f"       {link.get('url', '?')}")
        print()

    print(f"[+] {len(links)} link(s)")


def cmd_extract(url: str):
    from core.module_loader import get_extractor_for_url
    from urllib.parse import urlparse

    extractor = get_extractor_for_url(url)
    if not extractor:
        domain = urlparse(url).netloc.lstrip("www.")
        print(f"[!] No extractor found for domain: {domain}")
        print("    Add a .py file to extractors/ with DOMAINS = [...]")
        sys.exit(1)

    print(f"[*] Using extractor: {extractor.__name__}")
    print(f"[*] Input : {url}")
    print("[*] Extracting ...", end=" ", flush=True)

    result = extractor.extract(url)

    if result:
        print("OK")
        _hr()
        print(f"  {result}")
        _hr()
    else:
        print("FAILED")
        print("[!] Extractor returned None — page structure may have changed.")
        sys.exit(1)


def cmd_pipe(url: str):
    from core.module_loader import get_site_module_for_url, get_extractor_for_url, log_unknown_provider
    from urllib.parse import urlparse

    site = get_site_module_for_url(url)
    if not site:
        print(f"[!] No site module for: {urlparse(url).netloc}")
        sys.exit(1)

    print(f"[*] Site module : {site.NAME}")
    print(f"[*] Fetching links from: {url}")

    links = site.get_links(url)
    if not links:
        print("[!] No hoster links found on page.")
        sys.exit(1)

    print(f"[+] Found {len(links)} link(s)")
    print()

    for i, link in enumerate(links, 1):
        hoster_url = link.get("url", "")
        lang = link.get("language") or "?"
        hoster = link.get("hoster", "?")
        print(f"  [{i}] {hoster} ({lang}) → {hoster_url}")

        # If the link already points to an HLS playlist or other direct media URL,
        # treat it as resolved and return immediately (no extractor required).
        try:
            if hoster_url and re.search(r"(\.m3u8($|\?)|/master\.m3u8)", hoster_url, re.IGNORECASE):
                _header("Resolved media URL")
                print(f"  {hoster_url}")
                _hr()
                return
        except Exception:
            pass

        extractor = get_extractor_for_url(hoster_url)
        if not extractor:
            log_unknown_provider(hoster_url)
            print(f"       [skip] No extractor for {hoster} — logged to data/unknown_providers.json")
            continue

        print(f"       [try]  Extractor: {extractor.__name__} ... ", end="", flush=True)
        result = extractor.extract(hoster_url)
        if result:
            print("OK")
            _header("Resolved media URL")
            print(f"  {result}")
            _hr()
            return
        else:
            print("failed")

    print()
    print("[!] No extractor succeeded for any link.")
    sys.exit(1)


def cmd_download(url: str, language: str | None, download_dir: str, chunks: int):
    import time
    from urllib.parse import urlparse
    from core.download_manager import enqueue, get_entry

    prefs = {
        "download_dir": download_dir,
        "language": language,
        "chunks": chunks,
    }

    print(f"[*] Queuing download for: {url}")
    if language:
        print(f"[*] Language preference : {language}")
    print(f"[*] Download directory  : {download_dir}")
    print()

    ids = enqueue(
        episodes=[{"url": url}],
        anime_title=urlparse(url).path.rstrip("/").split("/")[-1],
        language=language,
        preferences=prefs,
    )
    download_id = ids[0]

    _STATUS_LABELS = {
        "pending":        "Waiting ...",
        "fetching_links": "Fetching hoster links ...",
        "resolving":      "Resolving hoster link ...",
        "extracting":     "Extracting media URL ...",
        "downloading":    "Downloading",
        "completed":      "Done",
        "error":          "Error",
        "cancelled":      "Cancelled",
    }

    last_status = None
    bar_width = 40

    try:
        while True:
            entry = get_entry(download_id)
            if not entry:
                print("\n[!] Download entry lost.")
                sys.exit(1)

            status = entry["status"]
            progress = entry.get("progress", 0.0)
            label = _STATUS_LABELS.get(status, status)

            if status == "downloading":
                dl    = entry.get("downloaded_bytes", 0)
                total = entry.get("total_bytes", 0)
                speed = entry.get("speed_bps", 0.0)
                eta   = entry.get("eta_s")

                filled = int(bar_width * progress / 100)
                bar = "█" * filled + "░" * (bar_width - filled)

                size_str  = f"  {_fmt_bytes(dl)} / {_fmt_bytes(total)}" if total else f"  {_fmt_bytes(dl)}"
                speed_str = f"  {_fmt_bytes(speed)}/s" if speed > 0 else ""
                eta_str   = f"  {_fmt_eta(eta)}" if eta is not None else ""

                print(f"\r  [{bar}] {progress:5.1f}%{size_str}{speed_str}{eta_str}   ",
                      end="", flush=True)
            elif status != last_status:
                if last_status == "downloading":
                    print()  # newline after progress bar
                print(f"  {label}", flush=True)

            last_status = status

            if status == "completed":
                print()
                _hr()
                print(f"  File saved: {entry.get('file_path', '?')}")
                _hr()
                return

            if status == "error":
                print()
                print(f"[!] {entry.get('error', 'Unknown error')}")
                sys.exit(1)

            if status == "cancelled":
                print()
                sys.exit(1)

            time.sleep(0.5)

    except KeyboardInterrupt:
        from core.download_manager import cancel
        cancel(download_id)
        print("\n[!] Cancelled.")
        sys.exit(1)


def cmd_test_site(query: str, site: str | None, limit: int):
    from core.module_loader import get_all_site_modules, get_extractor_for_url, has_extractor_for_name

    modules = get_all_site_modules()
    if not modules:
        print("[!] Keine Site-Module geladen. .py-Dateien in sites/ ablegen.")
        sys.exit(1)

    if site:
        test_modules = [m for m in modules if site.lower() in m.NAME.lower()]
        if not test_modules:
            available = ", ".join(m.NAME for m in modules)
            print(f"[!] Kein Modul für '{site}' gefunden.")
            print(f"    Verfügbar: {available}")
            sys.exit(1)
    else:
        test_modules = modules

    if len(test_modules) > 1:
        names = ", ".join(m.NAME for m in test_modules)
        print(f"[*] Teste {len(test_modules)} Sites gleichzeitig: {names}")
        print()

    def _get_first_ep_url(module, result):
        """For series: try to resolve the S01E01 URL. For movies: return url unchanged."""
        if result.get("type") != "series":
            return result["url"], ""
        url = result["url"]
        path = urlparse(url).path
        # URL already points to a specific episode
        if re.search(r's\d+e\d+', path, re.IGNORECASE):
            return url, ""
        if re.search(r'/staffel-\d+/episode-\d+', path):
            return url, ""
        if re.search(r'/filme/film-\d+', path):
            return url, "Film 1"
        # Navigate via get_episodes() to find S01E01
        if hasattr(module, "get_episodes"):
            try:
                ep_data = module.get_episodes(url)
                episodes = ep_data.get("episodes", {})
                if episodes:
                    try:
                        first_key = str(min(int(k) for k in episodes.keys()))
                    except (ValueError, TypeError):
                        first_key = sorted(episodes.keys())[0]
                    season = episodes[first_key]
                    if season:
                        ep = season[0]
                        s_n = ep.get("season", first_key)
                        e_n = ep.get("episode", 1)
                        return ep["url"], f"S{int(s_n):02d}E{int(e_n):02d}"
                movies = ep_data.get("movies", [])
                if movies:
                    return movies[0]["url"], "Film 1"
            except Exception as e:
                return url, f"(get_episodes fehlgeschlagen: {e})"
        return url, ""

    def _connectivity_check(base_url):
        """Returns an error string if the site is unreachable, else None."""
        import requests as _req
        _UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        try:
            r = _req.get(base_url, timeout=10, headers={"User-Agent": _UA}, allow_redirects=True)
            r.raise_for_status()
            return None
        except _req.exceptions.Timeout:
            return "Timeout (>10s)"
        except _req.exceptions.ConnectionError as e:
            msg = str(e)
            return f"Verbindungsfehler: {msg[:100]}"
        except _req.exceptions.HTTPError as e:
            return f"HTTP-Fehler: {e}"
        except Exception as e:
            return f"{type(e).__name__}: {str(e)[:100]}"

    def _test_one(module):
        name = module.NAME
        base_url = getattr(module, "BASE_URL", "")

        search_error = None
        results = []
        try:
            results = module.search(query)
        except Exception as e:
            search_error = f"{type(e).__name__}: {e}"

        if not results and not search_error:
            conn_err = _connectivity_check(base_url)
            search_error = conn_err if conn_err else "Keine Ergebnisse gefunden"

        tested = []
        for r in results[:limit]:
            ep_url, ep_label = _get_first_ep_url(module, r)
            links_error = None
            links = []
            try:
                raw = module.get_links(ep_url)
                for lk in raw:
                    ext = get_extractor_for_url(lk["url"])
                    if ext is None:
                        ext = has_extractor_for_name(lk.get("hoster", ""))
                    links.append({**lk, "known": bool(ext)})
            except Exception as e:
                links_error = f"{type(e).__name__}: {e}"
            if not links and not links_error:
                links_error = "Keine Hoster-Links gefunden"

            tested.append({
                "title":         r.get("title", "?"),
                "type":          r.get("type", "movie"),
                "year":          r.get("year"),
                "url":           r["url"],
                "episode_url":   ep_url,
                "episode_label": ep_label,
                "links":         links,
                "links_error":   links_error,
                "known":         sum(1 for l in links if l["known"]),
                "unknown":       sum(1 for l in links if not l["known"]),
            })

        return {
            "site":            name,
            "query":           query,
            "search_error":    search_error,
            "results":         tested,
            "titles_tested":   len(tested),
            "total_hosters":   sum(len(t["links"]) for t in tested),
            "known_hosters":   sum(t["known"] for t in tested),
            "unknown_hosters": sum(t["unknown"] for t in tested),
        }

    # Run tests — parallel when multiple sites
    if len(test_modules) == 1:
        all_results = [_test_one(test_modules[0])]
    else:
        workers = min(len(test_modules), 8)
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_test_one, m) for m in test_modules]
            all_results = [f.result() for f in concurrent.futures.as_completed(futs)]
        all_results.sort(key=lambda x: x["site"])

    W = 68
    total_titles = total_hosters = total_known = total_unknown = 0

    for sr in all_results:
        _hr("─", W)
        print(f"  {sr['site']}  ›  \"{sr['query']}\"")
        _hr("─", W)

        if sr["search_error"]:
            print(f"  [!] Suche fehlgeschlagen: {sr['search_error']}")
            print()
            continue

        if not sr["results"]:
            print("  Keine Ergebnisse zum Testen.")
            print()
            continue

        for i, r in enumerate(sr["results"], 1):
            type_tag = "[Film]" if r["type"] == "movie" else "[Serie]"
            year     = f" ({r['year']})" if r.get("year") else ""
            ep_note  = f"  →  {r['episode_label']}" if r.get("episode_label") else ""
            print(f"  {i}. {type_tag} {r['title']}{year}{ep_note}")
            print(f"     {r['episode_url']}")

            if r["links_error"]:
                print(f"     [!] {r['links_error']}")
            else:
                kn  = r["known"]
                un  = r["unknown"]
                tot = kn + un
                print(f"     Hoster: {tot} gefunden  ({kn} bekannt / {un} unbekannt)")
                for lk in r["links"]:
                    mark   = "✓" if lk["known"] else "✗"
                    lang   = lk.get("language") or "?"
                    hoster = lk.get("hoster") or urlparse(lk.get("url", "")).netloc
                    suffix = "  [unbekannt]" if not lk["known"] else ""
                    print(f"       {mark}  {hoster:<30} [{lang}]{suffix}")
            print()

        kn  = sr["known_hosters"]
        un  = sr["unknown_hosters"]
        tot = kn + un
        print(f"  Ergebnis: {sr['titles_tested']} Titel | {tot} Hoster ({kn} bekannt / {un} unbekannt)")
        print()

        total_titles   += sr["titles_tested"]
        total_hosters  += sr["total_hosters"]
        total_known    += sr["known_hosters"]
        total_unknown  += sr["unknown_hosters"]

    if len(all_results) > 1:
        _hr("═", W)
        tot = total_known + total_unknown
        print(
            f"  GESAMT  {len(all_results)} Sites | {total_titles} Titel | "
            f"{tot} Hoster ({total_known} bekannt / {total_unknown} unbekannt)"
        )
        _hr("═", W)


# ── entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description="AnyLoader testing CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_search = sub.add_parser("search", help="Search site modules")
    p_search.add_argument("query", help="Search query")
    p_search.add_argument("--site", metavar="NAME", default=None,
                          help="Restrict to site module(s) whose name contains NAME (e.g. filmpalast)")
    p_search.add_argument("--tmdb", action="store_true", default=False,
                          help="Show TMDB/cover resolution log lines (hidden by default)")

    p_links = sub.add_parser("links", help="Get hoster links from a content page")
    p_links.add_argument("url", help="Content page URL")

    p_extract = sub.add_parser("extract", help="Extract direct media URL from a hoster page")
    p_extract.add_argument("url", help="Hoster page URL (e.g. https://voe.sx/abc)")

    p_pipe = sub.add_parser("pipe", help="Full pipeline: links → extract")
    p_pipe.add_argument("url", help="Content page URL")

    p_dl = sub.add_parser("download", help="Full pipeline + download with live progress")
    p_dl.add_argument("url", help="Content page URL")
    p_dl.add_argument("--lang", metavar="LANG", default=None,
                      help="Preferred language (de-dub, en-sub, de-sub)")
    p_dl.add_argument("--dir", metavar="DIR", default="downloads",
                      help="Download directory (default: ./downloads)")
    p_dl.add_argument("--chunks", metavar="N", type=int, default=10,
                      help="Number of parallel chunks for direct file downloads (default: 10)")

    p_test = sub.add_parser("test-site",
                             help="Test search + hoster extraction for one or all sites")
    p_test.add_argument("query", help="Search query")
    p_test.add_argument("--site", metavar="NAME", default=None,
                        help="Restrict to a specific site (partial match, e.g. filmpalast). "
                             "Omit to test all sites in parallel.")
    p_test.add_argument("--limit", metavar="N", type=int, default=3,
                        help="Max results to test per site (default: 3)")

    args = parser.parse_args()

    # Configure logging: suppress TMDB/COVER noise unless --tmdb is passed.
    import logging as _logging
    from core.log_levels import TMDB, COVER, SEARCH
    _root = _logging.getLogger()
    if not _root.handlers:
        _logging.basicConfig(format="%(levelname)-8s %(name)s: %(message)s")
    show_tmdb = getattr(args, "tmdb", False)
    min_level = SEARCH if not show_tmdb else TMDB
    for name in ("core.cover_downloader",):
        _logging.getLogger(name).setLevel(min_level)

    if args.command == "search":
        cmd_search(args.query, args.site, verbose=getattr(args, "tmdb", False))
    elif args.command == "links":
        cmd_links(args.url)
    elif args.command == "extract":
        cmd_extract(args.url)
    elif args.command == "pipe":
        cmd_pipe(args.url)
    elif args.command == "download":
        cmd_download(args.url, args.lang, args.dir, args.chunks)
    elif args.command == "test-site":
        cmd_test_site(args.query, args.site, args.limit)


if __name__ == "__main__":
    main()
