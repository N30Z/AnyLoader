DOMAINS = ["tik.aether.mom"]


def extract(url: str) -> str | None:
    # tik.aether.mom URLs from get_links() are already direct HLS master playlists
    return url if url else None
