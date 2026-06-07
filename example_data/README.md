# `example_data/` — reference for the runtime `data/` folder

The application stores all of its runtime state in a `data/` folder at the
project root. That folder is **git-ignored** (see `.gitignore`), so it does not
exist in a fresh checkout and you will not find files such as `log_levels.json`
there until the app creates them (or you create them yourself).

This `example_data/` folder is committed and mirrors the structure of `data/`,
with representative example content for every file so you know the expected
shape of each one.

## Quick start

The app creates most files automatically on first run. To pre-seed config:

```bash
# copy the whole example tree as a starting point …
cp -r example_data data

# … or just grab the one file you need, e.g. the log level:
mkdir -p data
cp example_data/log_levels.json data/log_levels.json
```

Then edit `data/` to taste. Never commit `data/` — it holds personal state and,
in server mode, password hashes and push keys.

## Files

| File | Purpose | Created by |
| --- | --- | --- |
| `preferences.json` | Single-user UI/download preferences. | App on save |
| `log_levels.json` | Console log verbosity. | **You** (optional) |
| `subscriptions.json` | Series subscriptions (single-user mode). | App |
| `watch_progress.json` | Resume positions, keyed by file path. | App |
| `unknown_providers.json` | Tally of hoster URLs no extractor handled. | App |
| `users.json` | Accounts (server mode `--serv` only). | **You** / admin API |
| `vapid_keys.json` | Web-push VAPID keypair. | App (auto) |
| `push_subscriptions.json` | Browser push subscriptions. | App (auto) |
| `users/<name>/…` | Per-user data in server mode. | App / admin API |

### `log_levels.json`

The reason this folder exists. Controls how chatty the console is:

```json
{ "level": "INFO" }
```

Valid values (least → most filtered): `DEBUG`, `TMDB`, `COVER`, `SEARCH`,
`EXTRACT`, `INFO`, `WARNING`, `ERROR`. `DEBUG` is the most verbose. The custom
bands (`TMDB`/`COVER`/`SEARCH`/`EXTRACT`) are defined in `core/log_levels.py`.
The `LOG_LEVEL` environment variable overrides this file. Only the `level` key
is read; the `_comment` key in the example is ignored.

### `preferences.json`

Matches `DEFAULT_PREFS` in `core/routes.py`. `accent_color` is one of
`purple, blue, green, orange, red, pink, cyan` (or set `custom_accent_hex` and
use a custom accent). `default_language` is a display label
(`German Dub`, `English Sub`, `German Sub`). `chunks` is yt-dlp's
`--concurrent-fragments` value.

### `subscriptions.json`

Array of subscriptions. `language` is a display label; `notify` toggles new-
episode notifications; `auto_download` (single-user only) downloads new episodes
automatically. The `last_*`, `auto_downloaded_keys` and `pending_lang_keys`
fields are bookkeeping maintained by the subscription checker — start them as
shown and the app keeps them current.

### `watch_progress.json`

Object keyed by absolute media path → `{ current_time, duration, percentage }`
(seconds / seconds / 0–100). In server mode each user's progress lives in
`users/<name>/watch_progress.json` and keys are paths relative to that user's
library.

### `users.json` (server mode)

Only used when the app runs with `--serv`. There is **no auto-seeded admin**.
The easiest way to bootstrap the first account — or reset a forgotten
password — is the built-in CLI:

```bash
# create/reset the 'admin' account (prompts for the password, no echo)
python app.py set-password

# or name the account / pass the password inline / set the admin flag
python app.py set-password alice --no-admin
python app.py set-password admin -p 'your-password' --admin
```

It creates the account (new accounts are admins by default) or updates the
password of an existing one, hashing it correctly and creating the per-user
directory. After the first admin exists, additional users are also manageable
through the in-app admin UI / `/api/admin/users`.

If you prefer to edit this file by hand, `password_hash` must be a Werkzeug
hash — the examples use `REPLACE_ME_WITH_A_REAL_HASH` as a clearly invalid
placeholder. Generate a real one with:

```bash
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('your-password'))"
```

### `vapid_keys.json` & `push_subscriptions.json`

Both are managed automatically by `core/push.py`. `vapid_keys.json` is generated
on first run; the example shows only the shape and contains **invalid
placeholder keys** — if copied into `data/`, the app detects the bad PEM and
regenerates a real keypair. `push_subscriptions.json` is populated as browsers
opt into push. You normally never edit these by hand.

### `users/<name>/` (server mode)

Per-user state. Each user directory contains `downloads.json` (history of
proxied downloads), `subscriptions.json`, and `watch_progress.json` with the
same shapes as their single-user counterparts. The example includes a `alice`
user directory for reference.
