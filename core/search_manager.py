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

import logging
import re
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

def _normalise(title: str) -> str:
    """
    Return a canonical key for deduplication.
    Strips punctuation, year suffixes, and collapses whitespace.
    """
    t = title.lower()
    t = re.sub(r'\s*\(\d{4}\)\s*', ' ', t)  # remove (year)
    t = re.sub(r'[^a-z0-9\s]', '', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return t


def _merge_by_title(results: list[dict]) -> list[dict]:
    """
    Group results by normalised title.  Within each group the first result
    becomes the primary (its `url` / `site` / `cover` are kept at top level),
    and all site URLs are collected into `sources`.
    """
    groups: dict[str, dict] = {}
    order: list[str] = []  # preserves first-seen order

    for r in results:
        key = _normalise(r.get("title", ""))
        if not key:
            continue

        source_entry = {"site": r.get("site", ""), "url": r.get("url", "")}

        if key not in groups:
            groups[key] = dict(r)
            groups[key]["sources"] = [source_entry]
            order.append(key)
        else:
            existing = groups[key]
            # Avoid duplicate sources for the same site
            existing_sites = {s["site"] for s in existing["sources"]}
            if source_entry["site"] not in existing_sites:
                existing["sources"].append(source_entry)
            # Upgrade cover if the primary result has none
            if not existing.get("cover") and r.get("cover"):
                existing["cover"] = r["cover"]
            # Upgrade year if missing
            if not existing.get("year") and r.get("year"):
                existing["year"] = r["year"]

    return [groups[k] for k in order]
