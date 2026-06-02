"""
Searches all loaded site modules in parallel and returns a combined result list.
Results for the same title across multiple sites are merged into a single card
with a `sources` array listing every site that matched.

Expected by the frontend:
  POST /api/search  { "query": "...", "sites": ["aniworld.to", ...] }
  → { "success": true, "results": [ { title, url, type, site, cover, year, sources }, ... ] }

Each result's `sources` field:
  [{"site": "aniworld.to", "url": "https://..."}, {"site": "s.to", "url": "..."}, ...]

`url` and `site` are kept at the top level for backward compatibility and point
to the first (primary) source.

The "sites" filter is optional — if omitted or empty, all modules are queried.
"""

import html
import logging
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed

from core.module_loader import get_all_site_modules, get_site_module
from core.cover_downloader import enrich_results
from core.log_levels import SEARCH

logger = logging.getLogger(__name__)


def search(query: str, sites: list[str] | None = None) -> list[dict]:
    """
    Search across site modules in parallel, then merge results by title.

    Args:
        query: The search term entered by the user.
        sites: Optional list of site NAME values to restrict the search to.
               Pass None or an empty list to search all loaded modules.

    Returns:
        Flat list of result dicts.  Each has at minimum:
        title, url, type, site, cover, year, sources.
        Results from multiple sites with the same normalised title are merged
        into a single entry; `sources` lists every site URL for that title.
    """
    if sites:
        modules = [m for name in sites if (m := get_site_module(name)) is not None]
    else:
        modules = get_all_site_modules()

    if not modules:
        return []

    logger.log(SEARCH, "Searching %d module(s) for %r", len(modules), query)
    raw: list[dict] = []
    with ThreadPoolExecutor(max_workers=len(modules)) as executor:
        futures = {executor.submit(_safe_search, mod, query): mod for mod in modules}
        for future in as_completed(futures):
            raw.extend(future.result())

    logger.log(SEARCH, "Raw results: %d  →  merging by title", len(raw))
    merged = _merge_by_title(raw)
    logger.log(SEARCH, "Merged to %d unique title(s)  →  enriching covers", len(merged))
    result = enrich_results(merged)
    logger.log(SEARCH, "Search complete: returning %d result(s)", len(result))
    return result


def _safe_search(module, query: str) -> list[dict]:
    try:
        results = module.search(query) or []
        logger.log(SEARCH, "%s returned %d result(s)", getattr(module, "NAME", module), len(results))
        return results
    except Exception as exc:
        logger.log(SEARCH, "%s search failed: %s", getattr(module, "NAME", module), exc)
        return []


# ── title normalisation & merging ─────────────────────────────────────────────

# Separators used between a main title and its subtitle, e.g.
# "Rush - Alles für den Sieg", "Title: Subtitle", "Title | Part".
_SEP_RE = re.compile(r'\s*[-–—:|]\s*| / ')

# Metadata reliability per source. Sources backed by TMDB (aether) or a clean
# JSON API (moflix) report accurate type/year/cover; scraped HTML sites (e.g.
# kinoger, which lists movies as single-season "series") are least reliable.
_META_PRIORITY: dict[str, int] = {
    "aether.mom": 3,
    "moflix-stream.xyz": 2,
}


def _strip_accents(text: str) -> str:
    """Fold diacritics so 'für'→'fur', 'Pokémon'→'pokemon' match across sites."""
    text = text.replace("ß", "ss")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _normalise(title: str) -> str:
    """
    Return a canonical key for deduplication.
    Folds diacritics, strips punctuation and year suffixes, collapses whitespace.
    """
    t = _strip_accents(html.unescape(title).lower())
    t = re.sub(r'\(\s*\d{4}\s*\)', ' ', t)   # remove (year)
    t = re.sub(r'[^a-z0-9\s]', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return t


def _main_key(title: str) -> str:
    """Normalised form of the part before the first subtitle separator."""
    first = _SEP_RE.split(title, 1)[0]
    return _normalise(first)


def _year_of(r: dict) -> str:
    y = str(r.get("year") or "").strip()
    m = re.search(r'(19|20)\d{2}', y)
    return m.group(0) if m else ""


def _years_compatible(a: str, b: str) -> bool:
    """Two results may be the same title if years are equal or one is unknown."""
    return (not a) or (not b) or (a == b)


def _meta_rank(r: dict) -> int:
    return _META_PRIORITY.get(r.get("site", ""), 1)


def _merge_by_title(results: list[dict]) -> list[dict]:
    """
    Merge results that refer to the same title across sites.

    Matching is two-tier and diacritic-insensitive:
      1. Identical normalised titles group together.
      2. A bare title ("Rush") merges with its subtitled variant
         ("Rush - Alles für den Sieg") when the years are compatible — this is
         how the same film surfaces under different names on different sites.

    Within a merged group the most reliable source (TMDB/JSON-API backed)
    supplies the display `type`, `year`, and `cover`, while the most descriptive
    title is kept. `url`/`site` stay pinned to the first-seen source for
    backward compatibility, and every source is collected into `sources`.
    """
    # Pass 1 — bucket by exact normalised key, preserving first-seen order.
    buckets: dict[str, list[dict]] = {}
    order: list[str] = []
    for r in results:
        key = _normalise(r.get("title", ""))
        if not key:
            continue
        if key not in buckets:
            buckets[key] = []
            order.append(key)
        buckets[key].append(r)

    # Pass 2 — union buckets where one key is the bare main-title of another
    # ("rush" ⊆ "rush alles fur den sieg") and their years are compatible.
    parent = {k: k for k in order}

    def _find(k: str) -> str:
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    def _union(a: str, b: str) -> None:
        ra, rb = _find(a), _find(b)
        if ra != rb:
            parent[rb] = ra

    main_keys = {k: {_main_key(r.get("title", "")) for r in buckets[k]} for k in order}
    years = {k: {_year_of(r) for r in buckets[k] if _year_of(r)} for k in order}
    for a in order:
        for b in order:
            if a == b:
                continue
            # b is a subtitled variant whose main title equals bare title a
            if a in main_keys[b]:
                ya = next(iter(years[a]), "")
                yb = next(iter(years[b]), "")
                if _years_compatible(ya, yb):
                    _union(a, b)

    # Collect members per merged group, keeping first-seen order overall.
    merged_members: dict[str, list[dict]] = {}
    merged_order: list[str] = []
    for k in order:
        root = _find(k)
        if root not in merged_members:
            merged_members[root] = []
            merged_order.append(root)
        merged_members[root].extend(buckets[k])

    out: list[dict] = []
    for root in merged_order:
        members = merged_members[root]
        primary = members[0]  # first-seen — pins url/site for backward compat

        # Deduplicate sources by site, keeping first-seen order.
        sources: list[dict] = []
        seen_sites: set[str] = set()
        for m in members:
            site = m.get("site", "")
            if site in seen_sites:
                continue
            seen_sites.add(site)
            sources.append({"site": site, "url": m.get("url", "")})

        # Best-metadata source: highest reliability, then has-cover, then has-year.
        best = max(members, key=lambda m: (
            _meta_rank(m), bool(m.get("cover")), bool(_year_of(m)),
        ))
        # Most descriptive title (longest) so the subtitle survives the merge.
        title = max((m.get("title", "") for m in members), key=len)
        cover = best.get("cover") or next((m.get("cover") for m in members if m.get("cover")), None)
        year = best.get("year") or next((m.get("year") for m in members if m.get("year")), None)

        entry = dict(primary)
        entry["title"] = title
        entry["type"] = best.get("type") or primary.get("type")
        entry["cover"] = cover
        entry["year"] = year
        entry["sources"] = sources
        out.append(entry)

    return out
