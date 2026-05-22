# AnyLoader · V3 Frontend Deploy Bundle

This is a drop-in replacement for the AnyLoader frontend, ready to commit
to your repo.

## TL;DR

```bash
# From AnyLoader repo root:
cp -r path/to/deploy/web/templates/anyloader.html  web/templates/
cp -r path/to/deploy/web/static/anyloader          web/static/
cp    path/to/deploy/BACKEND_TODO.md               .
cp    path/to/deploy/MIGRATION.md                  .
```

Then add **one route** to `core/routes.py` (see `BACKEND_TODO.md §1`):

```python
@app.route("/v3")
def v3():
    return render_template("anyloader.html", preferences=_load_prefs())
```

Restart Flask, hit `/v3`, done.

## Documents

- **`BACKEND_TODO.md`** — everything that needs to happen on the Python
  side, in priority order. The first item is the only blocker.
- **`MIGRATION.md`** — frontend architecture, file-by-file reference, how
  to wire the remaining write actions, troubleshooting.

## What this gets you

- Single redesigned UI for desktop + mobile (no more separate templates).
- Live data from your existing `/api/*` endpoints — no API breakage.
- Geist typography, near-monochrome palette, green reserved for active
  downloads.
- Drops ~340 KB of legacy CSS/JS once you delete the old templates (see
  `BACKEND_TODO.md §9`).

## What this does NOT do

- It does not rewrite your Python. The Flask app stays exactly as is
  apart from the one new route.
- It does not delete the old frontend. `index.html`, `mobile_v2.html`,
  `app.js`, `style.css` stay where they are — V3 ships alongside them.
- It does not yet wire every write action (Start download, Subscribe,
  Save preference). The API client and live wrappers are in place; the
  button `onClick`s are a follow-up. See `MIGRATION.md`.

## Commit message

Suggested:

```
Add V3 redesigned frontend at /v3

New React-based UI sharing the existing Flask API. Adds:
  - web/templates/anyloader.html   single-page Jinja2 template
  - web/static/anyloader/          8 JSX modules, ~150 KB
  - BACKEND_TODO.md, MIGRATION.md  follow-up docs

Adds one route in core/routes.py. Existing /, /mobile_v2 untouched.
```
