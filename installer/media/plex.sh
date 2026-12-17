# shellcheck shell=bash
ms_define() {
    MS_NAME=plex; MS_USER=plex; MS_SERVICE=plexmediaserver
    MS_DEFAULT_PORT=32400; MS_LIB_ROOT_DOCKER=/data; MS_WEBPATH=/identity
}

ms_native_install() {
    case "${PM:-}" in
        apt)
            run curl -fsSL -o /usr/share/keyrings/plex.asc https://downloads.plex.tv/plex-keys/PlexSign.key
            write_file /etc/apt/sources.list.d/plexmediaserver.list 644 <<'EOF2'
deb [signed-by=/usr/share/keyrings/plex.asc] https://downloads.plex.tv/repo/deb public main
EOF2
            APT_UPDATED=0
            pkg_install plexmediaserver ;;
        dnf)
            write_file /etc/yum.repos.d/plex.repo 644 <<'EOF2'
[plexrepo]
name=PlexRepo
baseurl=https://downloads.plex.tv/repo/rpm/$basearch/
enabled=1
gpgkey=https://downloads.plex.tv/plex-keys/PlexSign.key
gpgcheck=1
EOF2
            pkg_install plexmediaserver ;;
        *) die "Native Plex-Installation hier nicht unterstützt (nur apt/dnf) – bitte Docker nutzen." ;;
    esac
}

ms_configure() {
    local prefs
    if [ "$MEDIA_MODE" = docker ]; then
        prefs="$DATA_DIR/config/Library/Application Support/Plex Media Server/Preferences.xml"
    else
        prefs="/var/lib/plexmediaserver/Library/Application Support/Plex Media Server/Preferences.xml"
    fi
    if [ -z "${PLEX_CLAIM_TOKEN:-}" ] && [ "$MEDIA_MODE" = docker ]; then
        warn "Kein Plex-Claim-Token: Server muss im Browser (http://localhost:32400/web) mit deinem Plex-Konto verknüpft werden."
        warn "Dort dann Bibliotheken anlegen: Serien → $LIB_ROOT/Series, Filme → $LIB_ROOT/Movies"
        return 0
    fi
    python3 "$REPO_DIR/installer/media_setup.py" plex --url "$MEDIA_URL" --plex-prefs "$prefs" \
        --series "$LIB_ROOT/Series" --movies "$LIB_ROOT/Movies"
}
