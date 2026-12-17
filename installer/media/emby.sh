# shellcheck shell=bash
ms_define() {
    MS_NAME=emby; MS_USER=emby; MS_SERVICE=emby-server
    MS_DEFAULT_PORT=8096; MS_LIB_ROOT_DOCKER=/media; MS_WEBPATH=/System/Info/Public
}

ms_native_install() {
    local pattern pkgfile url
    case "${PM:-}" in
        apt) pattern='emby-server-deb_.*_amd64\.deb' ;;
        dnf) pattern='emby-server-rpm_.*_x86_64\.rpm' ;;
        *)   die "Native Emby-Installation hier nicht unterstützt (nur apt/dnf, x86_64) – bitte Docker nutzen." ;;
    esac
    [ "$(uname -m)" = x86_64 ] || die "Native Emby-Pakete gibt es hier nur für x86_64 – bitte Docker nutzen."
    if [ "${DRY_RUN:-0}" = 1 ]; then
        info "[dry-run] würde neuestes Emby-Paket ($pattern) von github.com/MediaBrowser/Emby.Releases laden"
        return 0
    fi
    url=$(curl -fsSL https://api.github.com/repos/MediaBrowser/Emby.Releases/releases/latest \
        | python3 -c 'import json,re,sys
pat=re.compile(sys.argv[1])
for a in json.load(sys.stdin).get("assets",[]):
    if pat.fullmatch(a["name"]):
        print(a["browser_download_url"]); break' "$pattern") || true
    [ -n "$url" ] || die "Kein passendes Emby-Paket gefunden – bitte Docker nutzen oder manuell installieren."
    pkgfile=$(mktemp --suffix=".${url##*.}")
    curl -fsSL -o "$pkgfile" "$url"
    if [ "$PM" = apt ]; then run env DEBIAN_FRONTEND=noninteractive apt-get install -y "$pkgfile"; else run dnf install -y "$pkgfile"; fi
    rm -f "$pkgfile"
}

ms_configure() { media_configure_jellyfin_like emby; }
