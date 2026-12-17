#!/usr/bin/env python3
"""Best-effort first-run configuration of Jellyfin / Emby / Plex via their HTTP APIs.

Creates the admin user (Jellyfin/Emby fresh installs), then adds a "Series" (tvshows) and
a "Movies" library. Credentials are read from the MEDIA_PASS environment variable.
Exit code 0 = fully configured, 1 = something failed (caller prints manual instructions).
Stdlib only.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

AUTH = ('MediaBrowser Client="AnyLoader Installer", Device="installer", '
        'DeviceId="anyloader-installer", Version="1.0"')


def call(method, url, body=None, headers=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Accept": "application/json", "X-Emby-Authorization": AUTH}
    if body is not None:
        h["Content-Type"] = "application/json"
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return raw.decode(errors="replace")


def jellyfin_like(kind, a):
    base = a.url.rstrip("/")
    password = os.environ.get("MEDIA_PASS", "")
    pub = call("GET", base + "/System/Info/Public")
    if not pub.get("StartupWizardCompleted"):
        print(f"[{kind}] running first-run wizard")
        call("POST", base + "/Startup/Configuration",
             {"UICulture": "de-DE", "MetadataCountryCode": "DE", "PreferredMetadataLanguage": "de"})
        try:
            call("GET", base + "/Startup/User")  # creates the default user record
        except urllib.error.HTTPError:
            pass
        call("POST", base + "/Startup/User", {"Name": a.user, "Password": password})
        if kind == "jellyfin":
            call("POST", base + "/Startup/RemoteAccess",
                 {"EnableRemoteAccess": True, "EnableAutomaticPortMapping": False})
        call("POST", base + "/Startup/Complete")
        time.sleep(3)
    else:
        print(f"[{kind}] wizard already completed — logging in with the supplied credentials")

    auth = call("POST", base + "/Users/AuthenticateByName", {"Username": a.user, "Pw": password})
    token = auth["AccessToken"]
    hdr = {"X-Emby-Token": token}
    existing = call("GET", base + "/Library/VirtualFolders", headers=hdr) or []
    have = {(f.get("Name") or "").lower() for f in existing}
    for name, ctype, path in (("Series", "tvshows", a.series), ("Movies", "movies", a.movies)):
        if name.lower() in have:
            print(f"[{kind}] library {name} already exists")
            continue
        q = urllib.parse.urlencode({"name": name, "collectionType": ctype,
                                    "refreshLibrary": "true", "paths": path})
        call("POST", f"{base}/Library/VirtualFolders?{q}",
             {"LibraryOptions": {"PathInfos": [{"Path": path}]}}, headers=hdr)
        print(f"[{kind}] library {name} -> {path}")


def plex(a):
    base = a.url.rstrip("/")
    if a.claim:  # native install: claim the unclaimed local server
        try:
            call("POST", f"{base}/myplex/claim?token={urllib.parse.quote(a.claim)}")
            print("[plex] server claimed")
        except urllib.error.HTTPError as e:
            print(f"[plex] claim call failed ({e.code}) — continuing, maybe already claimed", file=sys.stderr)
    token = None
    for _ in range(60):  # token appears after the server has been claimed
        try:
            xml = open(a.plex_prefs, encoding="utf-8").read()
            m = re.search(r'PlexOnlineToken="([^"]+)"', xml)
            if m:
                token = m.group(1)
                break
        except OSError:
            pass
        time.sleep(2)
    if not token:
        raise RuntimeError("Plex is not claimed yet (no PlexOnlineToken) — claim token expired?")
    existing = call("GET", f"{base}/library/sections?X-Plex-Token={token}") or {}
    have = {d.get("title", "").lower()
            for d in existing.get("MediaContainer", {}).get("Directory", [])} if isinstance(existing, dict) else set()
    for name, typ, agent, scanner, path in (
            ("Series", "show", "tv.plex.agents.series", "Plex TV Series", a.series),
            ("Movies", "movie", "tv.plex.agents.movie", "Plex Movie", a.movies)):
        if name.lower() in have:
            print(f"[plex] library {name} already exists")
            continue
        q = urllib.parse.urlencode({"name": name, "type": typ, "agent": agent, "scanner": scanner,
                                    "language": "de-DE", "location": path, "X-Plex-Token": token})
        call("POST", f"{base}/library/sections?{q}")
        print(f"[plex] library {name} -> {path}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("kind", choices=["jellyfin", "emby", "plex"])
    p.add_argument("--url", required=True)
    p.add_argument("--user", default="admin")
    p.add_argument("--series", required=True)
    p.add_argument("--movies", required=True)
    p.add_argument("--plex-prefs", default="")
    p.add_argument("--claim", default="", help="Plex claim token (native installs)")
    a = p.parse_args()
    try:
        if a.kind == "plex":
            plex(a)
        else:
            jellyfin_like(a.kind, a)
    except Exception as e:  # best effort: report and let the installer print manual steps
        print(f"auto-configuration failed: {e}", file=sys.stderr)
        print(f"Add manually: Series -> {a.series}, Movies -> {a.movies}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
