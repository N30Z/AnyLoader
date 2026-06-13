"""
Custom log levels for AnyLoader.

Inserted between DEBUG (10) and INFO (20) so they can be used as independent
focus bands.  Set the LOG_LEVEL env var (or handler level) to control verbosity:

    DEBUG   = 10  full noise — HTTP round-trips, provider internals
    TMDB    = 12  TMDB API calls + match scoring
    COVER   = 14  cover resolution decisions + download_cover steps
    SEARCH  = 16  search orchestration (hits, merge, enrich)
    EXTRACT = 18  provider extraction steps
    HELPER  = 19  AnyLoader Helper companion API (resolve/manifest/releases)
    INFO    = 20  normal operational messages

Example:
    LOG_LEVEL=COVER  →  shows COVER + SEARCH + EXTRACT + HELPER + INFO + WARNING + ERROR
"""

import logging

TMDB    = 12
COVER   = 14
SEARCH  = 16
EXTRACT = 18
HELPER  = 19

logging.addLevelName(TMDB,    "TMDB")
logging.addLevelName(COVER,   "COVER")
logging.addLevelName(SEARCH,  "SEARCH")
logging.addLevelName(EXTRACT, "EXTRACT")
logging.addLevelName(HELPER,  "HELPER")
