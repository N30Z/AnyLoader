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
from core.cover_downloader import enrich_results, resolve_tmdb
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

    logger.log(SEARCH, "Raw results: %d  →  merging by TMDB identity", len(raw))
    merged = merge_results(raw)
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

# Metadata reliability per source. Sources backed by TMDB (aether) or a clean
# JSON API (moflix) report accurate type/year/cover; scraped HTML sites (e.g.
# kinoger, which lists movies as single-season "series") are least reliable.
_META_PRIORITY: dict[str, int] = {
    "aether.mom": 3,
    "moflix-stream.xyz": 2,
}

# aether.mom URLs carry the canonical TMDB id directly: /movie/{id} or /tv/{id}.
_AETHER_ID_RE = re.compile(r'/(movie|tv)/(\d+)')


def _strip_accents(text: str) -> str:
    """Fold diacritics so 'für'→'fur', 'Pokémon'→'pokemon' match across sites."""
    text = text.replace("ß", "ss")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _normalise(title: str) -> str:
    """
    Return a canonical key for deduplication.
    Folds diacritics, strips punctuation, year suffixes, and media-type
    suffix words, then collapses whitespace.
    """
    t = _strip_accents(html.unescape(title).lower())
    t = re.sub(r'\s*[\[(]\d{4}[\])]\s*', ' ', t)            # remove (2013) / [2013]
    t = re.sub(r'\b(film|serie|series|staffel|tv)\b', '', t) # trailing type words
    t = re.sub(r'[^a-z0-9\s]', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return t


def _year_of(r: dict) -> str:
    y = str(r.get("year") or "").strip()
    m = re.search(r'(19|20)\d{2}', y)
    return m.group(0) if m else ""


def _meta_rank(r: dict) -> int:
    return _META_PRIORITY.get(r.get("site", ""), 1)


def _tmdb_hint(members: list[dict]) -> str | None:
    """Best media-type hint for a bucket: 'movie'/'series' if the sources agree."""
    types = {m.get("type") for m in members if m.get("type")}
    if types == {"movie"}:
        return "movie"
    if types and types <= {"series", "tv", "anime"}:
        return "series"
    return None  # mixed/unknown → let the resolver try both


def _aether_identity(members: list[dict]) -> tuple[str, int] | None:
    """Read the canonical TMDB id straight off an aether.mom source URL, if any."""
    for m in members:
        if m.get("site") == "aether.mom":
            mm = _AETHER_ID_RE.search(m.get("url", ""))
            if mm:
                mt = "movie" if mm.group(1) == "movie" else "tv"
                return (mt, int(mm.group(2)))
    return None


def _finalise_group(members: list[dict], tmdb_poster: str | None = None) -> dict:
    """Collapse a group of same-identity results into one display entry."""
    primary = members[0]  # first-seen — pins url/site for backward compatibility

    sources: list[dict] = []
    seen_sites: set[str] = set()
    for m in members:
        site = m.get("site", "")
        if site in seen_sites:
            continue
        seen_sites.add(site)
        sources.append({"site": site, "url": m.get("url", "")})

    # Best-metadata source: highest reliability, then has-cover, then has-year.
    best = max(members, key=lambda m: (_meta_rank(m), bool(m.get("cover")), bool(_year_of(m))))
    title = max((m.get("title", "") for m in members), key=len)
    cover = (best.get("cover")
             or next((m.get("cover") for m in members if m.get("cover")), None)
             or tmdb_poster)
    year = best.get("year") or next((m.get("year") for m in members if m.get("year")), None)

    entry = dict(primary)
    entry["title"] = title
    entry["type"] = best.get("type") or primary.get("type")
    entry["cover"] = cover
    entry["year"] = year
    entry["sources"] = sources
    return entry


def merge_results(results: list[dict], resolver=resolve_tmdb) -> list[dict]:
    """
    Merge results that refer to the same title across sites, using TMDB ids as
    the identity key so different films that merely share a word ("Rush" vs
    "Rush Hour") and same-named remakes (Rush 1991 vs 2013) stay distinct.

    Strategy:
      1. Bucket by (normalised title, explicit year) — cheap, and keeps
         same-title/different-year entries apart up front.
      2. Resolve each bucket to a canonical ``(media_type, tmdb_id)`` — for
         free from aether.mom URLs, otherwise one TMDB lookup per bucket.
      3. Merge buckets that resolve to the same id. Buckets TMDB can't place
         (obscure titles, lookup failure) fall back to their own
         title+year key, so they dedup among themselves but never collapse
         into an unrelated film.

    *resolver* is injectable for testing; it must accept
    ``(title, year, media_type)`` and return ``{"media_type","id","poster_url"}``
    or ``None``.
    """
    # ── Pass 1: bucket by (normalised title, explicit year), preserving order.
    buckets: dict[tuple[str, str], list[dict]] = {}
    border: list[tuple[str, str]] = []
    for r in results:
        norm = _normalise(r.get("title", ""))
        if not norm:
            continue
        bkey = (norm, _year_of(r))
        if bkey not in buckets:
            buckets[bkey] = []
            border.append(bkey)
        buckets[bkey].append(r)

    # ── Pass 2: resolve a canonical identity per bucket (parallel TMDB lookups).
    def _identity(bkey: tuple[str, str]) -> tuple | None:
        members = buckets[bkey]
        ident = _aether_identity(members)
        if ident:
            return (*ident, None)  # (media_type, id, poster)
        title = max((m.get("title", "") for m in members), key=len)
        year = bkey[1] or None
        try:
            match = resolver(title, year, _tmdb_hint(members))
        except Exception as exc:  # network/parse failure → fall back to title key
            logger.log(SEARCH, "TMDB identity lookup failed for %r: %s", title, exc)
            match = None
        if match and match.get("id") is not None:
            return (match["media_type"], int(match["id"]), match.get("poster_url"))
        return None

    identities: dict[tuple[str, str], tuple | None] = {}
    if border:
        with ThreadPoolExecutor(max_workers=min(10, len(border))) as ex:
            for bkey, ident in zip(border, ex.map(_identity, border)):
                identities[bkey] = ident

    # ── Pass 3: group buckets by identity (or their own key when unresolved).
    group_members: dict[object, list[dict]] = {}
    group_poster: dict[object, str | None] = {}
    group_order: list[object] = []
    for bkey in border:
        ident = identities.get(bkey)
        gkey: object = ("tmdb", ident[0], ident[1]) if ident else ("title", *bkey)
        if gkey not in group_members:
            group_members[gkey] = []
            group_poster[gkey] = ident[2] if ident else None
            group_order.append(gkey)
        group_members[gkey].extend(buckets[bkey])
        if ident and not group_poster[gkey]:
            group_poster[gkey] = ident[2]

    return [_finalise_group(group_members[g], group_poster.get(g)) for g in group_order]
