"""
AnyLoader testing CLI

Commands:
  search   <query> [--site NAME]              Search site modules, print results
  links    <url>                              Get hoster links from a content page
  extract  <url>                             Resolve a hoster URL to a direct media URL
  pipe     <url>                             Full pipeline: links → extract (no download)
  download <url> [--lang LANG] [--dir DIR]   Full pipeline + download with progress

Examples:
  python cli.py search "avatar"
  python cli.py search "attack on titan" --site filmpalast.to
  python cli.py links "https://filmpalast.to/stream/avatar-fire-and-ash"
  python cli.py extract "https://voe.sx/xk1zpje8qrnc"
  python cli.py pipe "https://filmpalast.to/stream/avatar-fire-and-ash"
  python cli.py download "https://filmpalast.to/stream/avatar-fire-and-ash"
  python cli.py download "https://filmpalast.to/stream/avatar-fire-and-ash" --lang de-dub --dir ~/Downloads
"""

import argparse
import sys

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

def cmd_search(query: str, site: str | None):
    from core.search_manager import search
    from core.module_loader import get_all_site_modules

    modules = get_all_site_modules()
    if not modules:
        print("[!] No site modules loaded. Add .py files to sites/")
        sys.exit(1)

    loaded = [m.NAME for m in modules]
    print(f"[*] Loaded site modules: {', '.join(loaded)}")

    sites = [site] if site else None
    _header(f"Search: {query!r}")

    results = search(query, sites)

    if not results:
        print("  No results found.")
        return

    for i, r in enumerate(results, 1):
        type_tag = "[M]" if r.get("type") == "movie" else "[S]"
        year = f" ({r['year']})" if r.get("year") else ""
        print(f"  {i:>3}. {type_tag} {r['title']}{year}")
        print(f"       site : {r.get('site', '?')}")
        print(f"       url  : {r.get('url', '?')}")
        if r.get("cover"):
            print(f"       cover: {r['cover']}")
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
        episode_urls=[url],
        anime_title=urlparse(url).path.rstrip("/").split("/")[-1],
        language=language,
        preferences=prefs,
    )
    download_id = ids[0]

    _STATUS_LABELS = {
        "pending":        "Waiting ...",
        "fetching_links": "Fetching hoster links ...",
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
                          help="Restrict to a specific site module (e.g. filmpalast.to)")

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

    args = parser.parse_args()

    if args.command == "search":
        cmd_search(args.query, args.site)
    elif args.command == "links":
        cmd_links(args.url)
    elif args.command == "extract":
        cmd_extract(args.url)
    elif args.command == "pipe":
        cmd_pipe(args.url)
    elif args.command == "download":
        cmd_download(args.url, args.lang, args.dir, args.chunks)


if __name__ == "__main__":
    main()
