# shellcheck shell=bash
ms_define() {
    MS_NAME=jellyfin; MS_USER=jellyfin; MS_SERVICE=jellyfin
    MS_DEFAULT_PORT=8096; MS_LIB_ROOT_DOCKER=/media; MS_WEBPATH=/System/Info/Public
}

ms_native_install() {
    case "${PM:-}" in
        apt)
            local tmp; tmp=$(mktemp)
            info "Lade offizielles Jellyfin-Installationsskript (repo.jellyfin.org)"
            run curl -fsSL -o "$tmp" https://repo.jellyfin.org/install-debuntu.sh
            run bash "$tmp"
            rm -f "$tmp" ;;
        dnf)
            run curl -fsSL -o /etc/yum.repos.d/jellyfin.repo https://repo.jellyfin.org/jellyfin_team.repo.fedora
            pkg_install jellyfin ;;
        pacman) pkg_install jellyfin-server jellyfin-web ;;
        *) die "Native Jellyfin-Installation auf diesem System nicht unterstützt – bitte Docker nutzen." ;;
    esac
}

ms_configure() { media_configure_jellyfin_like jellyfin; }
