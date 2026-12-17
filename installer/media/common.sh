# shellcheck shell=bash
# AnyLoader installer — media server orchestration shared by jellyfin/emby/plex.
#
# A server module (installer/media/<name>.sh) must define:
#   ms_define            sets MS_NAME MS_USER MS_SERVICE MS_DEFAULT_PORT MS_LIB_ROOT_DOCKER MS_WEBPATH
#   ms_native_install    installs the server natively (apt/dnf/pacman)
#   ms_configure         best-effort API configuration of the libraries

media_timezone() {
    local tz=""
    tz=$(timedatectl show -p Timezone --value 2>/dev/null || true)
    [ -z "$tz" ] && [ -f /etc/timezone ] && tz=$(cat /etc/timezone)
    echo "${tz:-UTC}"
}

media_ensure_user() { # USER — for Docker mode (native packages create their own user)
    if id "$1" >/dev/null 2>&1; then
        run usermod -aG "$MEDIA_GROUP" "$1"
    else
        run useradd --system --no-create-home --shell /usr/sbin/nologin -g "$MEDIA_GROUP" "$1"
    fi
}

media_docker_deploy() {
    local dir="/opt/anyloader-media/$MS_NAME"
    DATA_DIR="/var/lib/anyloader-media/$MS_NAME"
    MEDIA_UID=$(uid_of "$MS_USER"); MEDIA_GID=$(gid_of "$MEDIA_GROUP"); MEDIA_GID=${MEDIA_GID:-991}
    TZ_NAME=$(media_timezone)
    if selinux_enforcing; then CFG_Z=":z"; else CFG_Z=""; fi
    export MEDIA_UID MEDIA_GID MEDIA_PORT DATA_DIR DOWNLOAD_DIR CFG_Z TZ_NAME PLEX_CLAIM_TOKEN

    run mkdir -p "$DATA_DIR/config" "$DATA_DIR/cache" "$DATA_DIR/transcode" "$dir"
    run chown -R "$MS_USER:$MEDIA_GROUP" "$DATA_DIR"
    render_template "$REPO_DIR/installer/templates/$MS_NAME.compose.yml" \
        | write_file "$dir/docker-compose.yml" 600
    local dc; dc=$(docker_compose_cmd 2>/dev/null || echo "docker compose")
    # shellcheck disable=SC2086
    run $dc -f "$dir/docker-compose.yml" up -d
}

media_install() {
    [ "$MEDIA_SERVER" = none ] && return 0
    # shellcheck source=/dev/null
    source "$REPO_DIR/installer/media/$MEDIA_SERVER.sh"
    ms_define
    header "Medienserver: $MS_NAME"

    # Docker vs. native
    if [ "$MEDIA_MODE" = auto ]; then
        if docker_usable; then MEDIA_MODE=docker; else MEDIA_MODE=native; fi
    fi
    info "Installationsart: $MEDIA_MODE"

    # Port (Docker only — native packages bind their default port)
    MEDIA_PORT=$MS_DEFAULT_PORT
    if [ "$MEDIA_MODE" = docker ] && [ "$MS_NAME" != plex ]; then
        MEDIA_PORT=$(next_free_port "$MS_DEFAULT_PORT")
        [ "$MEDIA_PORT" != "$MS_DEFAULT_PORT" ] && info "Port $MS_DEFAULT_PORT belegt – verwende $MEDIA_PORT"
    elif port_in_use "$MS_DEFAULT_PORT" && [ "${DRY_RUN:-0}" != 1 ]; then
        warn "Port $MS_DEFAULT_PORT ist bereits belegt – evtl. läuft schon ein anderer Medienserver."
    fi

    if [ "$MEDIA_MODE" = docker ]; then
        docker_usable || [ "${DRY_RUN:-0}" = 1 ] || die "Docker ist nicht nutzbar (docker info / docker compose fehlgeschlagen)."
        media_ensure_user "$MS_USER"
        declare -F ms_ask_claim >/dev/null && ms_ask_claim   # token must be known before the container starts
        media_docker_deploy
        LIB_ROOT=$MS_LIB_ROOT_DOCKER
    else
        ms_native_install
        run usermod -aG "$MEDIA_GROUP" "$MS_USER"
        run systemctl enable "$MS_SERVICE"
        run systemctl restart "$MS_SERVICE"
        declare -F ms_ask_claim >/dev/null && ms_ask_claim   # asked only now: the token lives ~4 minutes
        LIB_ROOT=$DOWNLOAD_DIR
    fi

    perm_check_path "$MS_USER" "$DOWNLOAD_DIR"
    perm_check_writable "$MS_USER" "$DOWNLOAD_DIR"
    [ "$MEDIA_MODE" = native ] && perm_service_umask "$MS_SERVICE"

    MEDIA_URL="http://127.0.0.1:$MEDIA_PORT"
    if [ "${DRY_RUN:-0}" = 1 ]; then
        info "[dry-run] Bibliotheken würden angelegt: $LIB_ROOT/Series, $LIB_ROOT/Movies"
        return 0
    fi
    info "Warte auf $MS_NAME ($MEDIA_URL)…"
    if wait_http "$MEDIA_URL$MS_WEBPATH" 120; then
        ms_configure || warn "Automatische Einrichtung unvollständig – bitte Bibliotheken manuell anlegen."
    else
        warn "$MS_NAME antwortet nicht auf $MEDIA_URL – Einrichtung bitte manuell im Browser abschließen."
    fi
    MEDIA_URL_PUBLIC="http://localhost:$MEDIA_PORT"
    MEDIA_SUMMARY="$MS_NAME: http://localhost:$MEDIA_PORT   Bibliotheken: $LIB_ROOT/Series, $LIB_ROOT/Movies"
}

# Shared by Jellyfin/Emby (same wizard API).
media_configure_jellyfin_like() { # KIND
    MEDIA_PASS="$MEDIA_ADMIN_PASS" python3 "$REPO_DIR/installer/media_setup.py" "$1" \
        --url "$MEDIA_URL" --user "$MEDIA_ADMIN_USER" \
        --series "$LIB_ROOT/Series" --movies "$LIB_ROOT/Movies"
}
