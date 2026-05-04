"""
Searches all loaded site modules in parallel and returns a flat, combined result list.

Expected by the frontend:
  POST /api/search  { "query": "...", "sites": ["aniworld.to", ...] }
  → { "success": true, "results": [ { title, url, type, site, cover, year }, ... ] }

The "sites" filter is optional — if omitted or empty, all modules are queried.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed

from core.module_loader import get_all_site_modules, get_site_module
from core.cover_downloader import enrich_results


def search(query: str, sites: list[str] | None = None) -> list[dict]:
    """
    Search across site modules in parallel.

    Args:
        query: The search term entered by the user.
        sites: Optional list of site NAME values to restrict the search to.
               Pass None or an empty list to search all loaded modules.

    Returns:
        Flat list of result dicts, each containing at minimum:
        title, url, type, site, cover, year.
    """
    if sites:
        modules = [m for name in sites if (m := get_site_module(name)) is not None]
    else:
        modules = get_all_site_modules()

    if not modules:
        return []

    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=len(modules)) as executor:
        futures = {executor.submit(_safe_search, mod, query): mod for mod in modules}
        for future in as_completed(futures):
            results.extend(future.result())

    return enrich_results(results)


def _safe_search(module, query: str) -> list[dict]:
    try:
        return module.search(query) or []
    except Exception:
        return []
