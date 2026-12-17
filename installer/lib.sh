# shellcheck shell=bash
# AnyLoader installer — shared helpers (sourced by install.sh, never executed directly).

if [ -t 1 ]; then
    C_RED=$'\033[0;31m'; C_GREEN=$'\033[0;32m'; C_YELLOW=$'\033[1;33m'; C_BLUE=$'\033[0;34m'; C_NC=$'\033[0m'
else
    C_RED=""; C_GREEN=""; C_YELLOW=""; C_BLUE=""; C_NC=""
fi

header() { printf '\n%s━━ %s ━━%s\n' "$C_BLUE" "$1" "$C_NC"; }
info()   { printf '%sℹ  %s%s\n' "$C_YELLOW" "$1" "$C_NC"; }
ok()     { printf '%s✔  %s%s\n' "$C_GREEN" "$1" "$C_NC"; }
warn()   { printf '%s⚠  %s%s\n' "$C_YELLOW" "$1" "$C_NC" >&2; }
die()    { printf '%s✘  %s%s\n' "$C_RED" "$1" "$C_NC" >&2; exit 1; }

# run CMD… — execute, or only print the command in --dry-run mode.
run() {
    if [ "${DRY_RUN:-0}" = 1 ]; then
        printf '[dry-run] %s\n' "$*"
        return 0
    fi
    "$@"
}

# run_as USER CMD… — run a command as another user (dry-run aware).
run_as() {
    local u=$1; shift
    run runuser -u "$u" -- "$@"
}

# write_file PATH MODE  (content on stdin)
write_file() {
    local path=$1 mode=${2:-644}
    if [ "${DRY_RUN:-0}" = 1 ]; then
        printf '[dry-run] write %s (mode %s):\n' "$path" "$mode"
        sed 's/^/    | /'
        return 0
    fi
    mkdir -p "$(dirname "$path")"
    cat > "$path"
    chmod "$mode" "$path"
}

# ── prompts ──────────────────────────────────────────────────────────────────
ask() { # VAR PROMPT DEFAULT
    local __var=$1 __prompt=$2 __def=${3:-} __ans=""
    if [ "${ASSUME_YES:-0}" = 1 ]; then printf -v "$__var" '%s' "$__def"; return 0; fi
    read -r -p "$__prompt [$__def]: " __ans || __ans=""
    printf -v "$__var" '%s' "${__ans:-$__def}"
}

ask_yn() { # PROMPT [y|n]
    local def=${2:-y} ans=""
    if [ "${ASSUME_YES:-0}" = 1 ]; then [ "$def" = y ]; return; fi
    read -r -p "$1 [$( [ "$def" = y ] && echo Y/n || echo y/N )]: " ans || ans=""
    ans=${ans:-$def}
    case "$ans" in y|Y|j|J|yes|ja) return 0 ;; *) return 1 ;; esac
}

choose() { # VAR PROMPT DEFAULT OPTION…   (accepts number or option name)
    local __var=$1 __prompt=$2 __def=$3; shift 3
    local opts=("$@") i ans=""
    if [ "${ASSUME_YES:-0}" = 1 ]; then printf -v "$__var" '%s' "$__def"; return 0; fi
    echo "$__prompt"
    for i in "${!opts[@]}"; do printf '  %d) %s\n' "$((i+1))" "${opts[$i]}"; done
    read -r -p "Auswahl [$__def]: " ans || ans=""
    ans=${ans:-$__def}
    if [[ "$ans" =~ ^[0-9]+$ ]] && [ "$ans" -ge 1 ] && [ "$ans" -le "${#opts[@]}" ]; then
        ans=${opts[$((ans-1))]}
    fi
    local o
    for o in "${opts[@]}"; do
        if [ "$o" = "$ans" ]; then printf -v "$__var" '%s' "$ans"; return 0; fi
    done
    die "Ungültige Auswahl: $ans"
}

gen_password() { python3 -c 'import secrets; print(secrets.token_urlsafe(12))'; }

# ── system detection ─────────────────────────────────────────────────────────
detect_pm() {
    if   command -v apt-get >/dev/null 2>&1; then PM=apt
    elif command -v dnf     >/dev/null 2>&1; then PM=dnf
    elif command -v pacman  >/dev/null 2>&1; then PM=pacman
    else PM=""; fi
}

APT_UPDATED=0
pkg_install() {
    case "${PM:-}" in
        apt)
            if [ "$APT_UPDATED" = 0 ]; then run apt-get update -qq; APT_UPDATED=1; fi
            run env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$@" ;;
        dnf)    run dnf install -y -q "$@" ;;
        pacman) run pacman -S --noconfirm --needed "$@" ;;
        *)      die "Kein unterstützter Paketmanager (apt/dnf/pacman) gefunden – bitte Abhängigkeiten manuell installieren." ;;
    esac
}

port_in_use() {
    local p=$1
    if command -v ss >/dev/null 2>&1; then
        ss -ltn 2>/dev/null | awk '{print $4}' | grep -Eq "[:.]$p\$"
    else
        (exec 3<>"/dev/tcp/127.0.0.1/$p") 2>/dev/null
    fi
}

next_free_port() { # START
    local p=$1
    while port_in_use "$p"; do p=$((p+1)); done
    echo "$p"
}

# Finds a Python >= 3.11; prints its path.
find_python() {
    local c
    for c in python3.13 python3.12 python3.11 python3; do
        if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3,11))' 2>/dev/null; then
            command -v "$c"; return 0
        fi
    done
    return 1
}

uid_of() { id -u "$1" 2>/dev/null || echo 990; }
gid_of() { getent group "$1" 2>/dev/null | cut -d: -f3 || true; }

# render_template FILE — substitutes @VAR@ placeholders from the environment.
render_template() {
    local f=$1 out
    out=$(cat "$f")
    local v
    for v in MEDIA_UID MEDIA_GID MEDIA_PORT DATA_DIR DOWNLOAD_DIR CFG_Z RO_Z TZ_NAME PLEX_CLAIM_TOKEN; do
        out=${out//@$v@/${!v:-}}
    done
    printf '%s\n' "$out"
}

docker_compose_cmd() {
    if docker compose version >/dev/null 2>&1; then echo "docker compose"
    elif command -v docker-compose >/dev/null 2>&1; then echo "docker-compose"
    else return 1; fi
}

docker_usable() {
    command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1 && docker_compose_cmd >/dev/null
}

selinux_enforcing() {
    command -v getenforce >/dev/null 2>&1 && [ "$(getenforce 2>/dev/null)" = Enforcing ]
}

wait_http() { # URL SECONDS
    local url=$1 n=${2:-60} i
    for ((i=0; i<n; i++)); do
        if curl -fsS -o /dev/null --max-time 3 "$url" 2>/dev/null; then return 0; fi
        sleep 1
    done
    return 1
}
