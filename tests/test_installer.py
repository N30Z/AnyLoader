"""Smoke tests for install.sh — only --dry-run, never touches the system."""
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ["install.sh", *map(str, (p.relative_to(ROOT) for p in (ROOT / "installer").rglob("*.sh")))]


def run(*args):
    return subprocess.run(["bash", str(ROOT / "install.sh"), "--dry-run", "--yes", *args],
                          capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize("script", SCRIPTS)
def test_syntax(script):
    assert subprocess.run(["bash", "-n", str(ROOT / script)]).returncode == 0


def test_python_helper_compiles():
    import py_compile
    py_compile.compile(str(ROOT / "installer" / "media_setup.py"), doraise=True)


def test_dry_run_without_media_server():
    r = run("--download-dir", "/srv/test/dl", "--port", "5123")
    assert r.returncode == 0, r.stderr
    out = r.stdout
    assert "ANYLOADER_PORT=5123" in out
    assert "chmod g+rwxs /srv/test/dl /srv/test/dl/Series /srv/test/dl/Movies" in out
    assert "chown -R" not in out.split("Download-Ordner")[1].split("Dateien nach")[0]   # never take over an existing library
    assert "setfacl" in out
    assert "UMask=0002" in out and "SupplementaryGroups=media" in out
    assert "requirements.txt" in out and "camoufox fetch" in out
    assert "download_dir=/srv/test/dl" in out
    assert "Medienserver:" not in out


@pytest.mark.parametrize("server,mount,port", [
    ("jellyfin", "/srv/test/dl:/media", '"8096:8096"'),
    ("emby", "/srv/test/dl:/media", '"8096:8096"'),
    ("plex", "/srv/test/dl:/data", "network_mode: host"),
])
def test_dry_run_docker_compose(server, mount, port):
    r = run("--download-dir", "/srv/test/dl", "--media-server", server, "--media-mode", "docker")
    assert r.returncode == 0, r.stderr
    assert mount in r.stdout          # library mounted read-only
    assert port in r.stdout
    assert "@" not in "".join(l for l in r.stdout.splitlines() if "|" in l and "image:" in l)
    assert "@MEDIA_" not in r.stdout  # all placeholders substituted


@pytest.mark.parametrize("server", ["jellyfin", "emby", "plex"])
def test_dry_run_native(server):
    r = run("--media-server", server, "--media-mode", "native")
    assert r.returncode == 0, r.stderr


def test_invalid_options_rejected():
    assert subprocess.run(["bash", str(ROOT / "install.sh"), "--media-server", "foo"],
                          capture_output=True).returncode == 2
    assert subprocess.run(["bash", str(ROOT / "install.sh"), "--bogus"],
                          capture_output=True).returncode == 2


def test_default_port_80_grants_bind_capability():
    r = run()
    assert r.returncode == 0, r.stderr
    assert "ANYLOADER_PORT=80" in r.stdout or "ANYLOADER_PORT=81" in r.stdout  # 81 if 80 is busy on the host
    if "ANYLOADER_PORT=80" in r.stdout:
        assert "AmbientCapabilities=CAP_NET_BIND_SERVICE" in r.stdout


def test_high_port_has_no_bind_capability():
    assert "AmbientCapabilities" not in run("--port", "5123").stdout


def test_install_dir_is_rendered_into_unit():
    r = run("--install-dir", "/srv/al")
    assert r.returncode == 0, r.stderr
    assert "WorkingDirectory=/srv/al" in r.stdout
    assert "ExecStart=/srv/al/.venv/bin/python" in r.stdout
    assert "/opt/anyloader/" not in r.stdout.split("anyloader@.service (mode")[1].split("[dry-run] write /etc/systemd/system/anyloader@.service.d")[0]


def test_relative_install_dir_rejected():
    r = run("--install-dir", "relative/dir")
    assert r.returncode != 0


def test_media_server_mount_is_writable():
    r = run("--download-dir", "/srv/test/dl", "--media-server", "jellyfin", "--media-mode", "docker")
    assert "/media:ro" not in r.stdout
    assert "/srv/test/dl:/media" in r.stdout


def test_unit_splits_instance_args():
    # systemd does NOT word-split ${VAR}; only $VAR is split into separate arguments.
    unit = (ROOT / "anyloader@.service").read_text()
    exec_line = next(l for l in unit.splitlines() if l.startswith("ExecStart="))
    assert "$ANYLOADER_ARGS" in exec_line and "${ANYLOADER_ARGS}" not in exec_line


def test_etc_anyloader_is_world_traversable():
    out = run().stdout
    assert "chmod 755 /etc/anyloader" in out
