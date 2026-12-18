# PyInstaller spec — builds the launcher (onedir). The app sources (core/, sites/, extractors/,
# web/, app.py) are NOT frozen; build.ps1 copies them as plain files to <dist>/app so that
# module_loader's runtime discovery of sites/extractors keeps working and fixes stay patchable.
# Run from the repo root:  pyinstaller windows/anyloader.spec --noconfirm
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas, binaries, hiddenimports = [], [], []
for pkg in ("flask", "werkzeug", "jinja2", "curl_cffi", "yt_dlp", "bs4", "jsbeautifier",
            "camoufox", "playwright", "cryptography", "webview", "pystray", "certifi"):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hiddenimports += h
    except Exception:
        pass
# stdlib/3rd-party modules that sites/extractors (loaded from plain files) may import
hiddenimports += collect_submodules("requests") + collect_submodules("urllib3")
hiddenimports += ["html.parser", "xml.etree.ElementTree", "sqlite3", "zoneinfo", "asyncio",
                  "concurrent.futures", "hmac", "hashlib", "base64", "binascii", "secrets"]

a = Analysis(["launcher.py"], pathex=[".."], datas=datas, binaries=binaries,
             hiddenimports=hiddenimports, excludes=["tkinter", "pytest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="AnyLoader",
          console=False, icon="build/AnyLoader.ico", upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="AnyLoader", upx=False)
