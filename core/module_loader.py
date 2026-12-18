"""
Auto-discovers and loads site modules from sites/ and extractor modules from
extractors/. Modules are loaded lazily on first access and cached for the
lifetime of the process.

Site modules are keyed by their NAME attribute.
Extractor modules are keyed by each domain in their DOMAINS list.
"""

import importlib.util
import json
import threading
from pathlib import Path
from urllib.parse import urlparse

from core.paths import APP_ROOT as _ROOT, DATA_DIR  # noqa: E402
_SITES_DIR = _ROOT / "sites"
_EXTRACTORS_DIR = _ROOT / "extractors"
_UNKNOWN_FILE = DATA_DIR / "unknown_providers.json"

_lock = threading.Lock()
_sites: dict | None = None        # NAME -> module
_extractors: dict | None = None   # domain -> module


# ── public API ────────────────────────────────────────────────────────────────

def get_all_site_modules() -> list:
    return list(_load_sites().values())


def get_site_module(name: str):
    """Look up a site module by its NAME string."""
    return _load_sites().get(name)


def get_site_module_for_url(url: str):
    """Look up the site module whose BASE_URL (or MIRROR_DOMAINS) matches the given URL."""
    netloc = _strip_www(_netloc(url))
    for module in _load_sites().values():
        if netloc == _strip_www(_netloc(getattr(module, "BASE_URL", ""))):
            return module
        mirrors = getattr(module, "MIRROR_DOMAINS", [])
        if any(netloc == _strip_www(m.lower()) for m in mirrors):
            return module
    return None


def get_extractor_for_url(url: str):
    """Return the extractor module that handles the given hoster URL, or None."""
    domain = _strip_www(_netloc(url))
    return _load_extractors().get(domain)


def has_extractor_for_name(name: str) -> bool:
    """
    Return True if any registered extractor domain starts with or contains name.
    Used to check unresolved hoster names (e.g. "voe" → matches "voe.sx").
    """
    name = name.lower().strip()
    if not name:
        return False
    return any(name in domain or domain.startswith(name) for domain in _load_extractors())


def log_unknown_provider(url: str):
    """Log an unrecognised hoster URL: increment count and collect example links."""
    domain = _strip_www(_netloc(url))
    if not domain:
        return
    _UNKNOWN_FILE.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        data: dict = {}
        if _UNKNOWN_FILE.exists():
            try:
                data = json.loads(_UNKNOWN_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        entry = data.get(domain)
        # migrate old int-only entries
        if not isinstance(entry, dict):
            entry = {"count": entry or 0, "links": []}
        entry["count"] += 1
        if url not in entry["links"]:
            entry["links"].append(url)
        data[domain] = entry
        _UNKNOWN_FILE.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


def reload_modules():
    """Clear the module cache so the next call re-scans the directories."""
    global _sites, _extractors
    with _lock:
        _sites = None
        _extractors = None


# ── internal ──────────────────────────────────────────────────────────────────

def _load_sites() -> dict:
    global _sites
    if _sites is not None:
        return _sites
    with _lock:
        if _sites is None:
            raw = _load_from_dir(_SITES_DIR, required=("NAME", "BASE_URL", "search", "get_links"))
            _sites = {m.NAME: m for m in raw.values()}
    return _sites


def _load_extractors() -> dict:
    global _extractors
    if _extractors is not None:
        return _extractors
    with _lock:
        if _extractors is None:
            raw = _load_from_dir(_EXTRACTORS_DIR, required=("DOMAINS", "extract"))
            mapping: dict = {}
            for module in raw.values():
                for domain in module.DOMAINS:
                    mapping[_strip_www(domain.lower())] = module
            _extractors = mapping
    return _extractors


def _load_from_dir(directory: Path, required: tuple) -> dict:
    modules: dict = {}
    if not directory.is_dir():
        return modules
    for path in sorted(directory.glob("*.py")):
        if path.stem.startswith("_"):
            continue
        try:
            spec = importlib.util.spec_from_file_location(path.stem, path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            if all(hasattr(module, attr) for attr in required):
                modules[path.stem] = module
        except Exception:
            pass  # broken module — skip silently
    return modules


def _netloc(url: str) -> str:
    return urlparse(url).netloc.lower()


def _strip_www(domain: str) -> str:
    return domain[4:] if domain.startswith("www.") else domain
