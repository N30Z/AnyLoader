"""
Web Push (RFC 8291 / RFC 8188 / RFC 8292 VAPID) without pywebpush.
Uses only the system 'cryptography' library.
"""

import base64
import hashlib
import hmac
import json
import logging
import os
import struct
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

_APP_ROOT = Path(__file__).parent.parent
DATA_DIR = _APP_ROOT / "data"
_VAPID_FILE = DATA_DIR / "vapid_keys.json"
_SUBS_FILE = DATA_DIR / "push_subscriptions.json"

VAPID_SUBJECT = "mailto:buttler.jan.jb@gmail.com"


# ── base64url helpers ─────────────────────────────────────────────────────────

def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64url_decode(s: str) -> bytes:
    s = s + "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s)


# ── HKDF (RFC 5869) ──────────────────────────────────────────────────────────

def _hkdf_extract(salt: bytes, ikm: bytes) -> bytes:
    return hmac.new(salt, ikm, hashlib.sha256).digest()


def _hkdf_expand(prk: bytes, info: bytes, length: int) -> bytes:
    okm = b""
    t = b""
    for i in range(1, (length + 31) // 32 + 1):
        t = hmac.new(prk, t + info + bytes([i]), hashlib.sha256).digest()
        okm += t
    return okm[:length]


# ── VAPID key management ──────────────────────────────────────────────────────

def _load_vapid_keys() -> dict:
    """Load or generate VAPID P-256 keys. Returns {"private_pem": str, "public_b64url": str}."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import serialization

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    if _VAPID_FILE.exists():
        try:
            keys = json.loads(_VAPID_FILE.read_text(encoding="utf-8"))
            serialization.load_pem_private_key(keys["private_pem"].encode(), password=None)
            return keys
        except Exception:
            pass

    private_key = ec.generate_private_key(ec.SECP256R1())
    pub_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()

    keys = {"private_pem": priv_pem, "public_b64url": _b64url_encode(pub_bytes)}
    _VAPID_FILE.write_text(json.dumps(keys, indent=2), encoding="utf-8")
    logger.info("Generated new VAPID key pair")
    return keys


def get_vapid_public_key() -> str:
    return _load_vapid_keys()["public_b64url"]


# ── Push subscription storage ─────────────────────────────────────────────────

_subs_lock = threading.Lock()


def load_subscriptions() -> list:
    try:
        if _SUBS_FILE.exists():
            return json.loads(_SUBS_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return []


def save_subscriptions(subs: list) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    _SUBS_FILE.write_text(json.dumps(subs, indent=2), encoding="utf-8")


def add_subscription(sub: dict) -> None:
    with _subs_lock:
        subs = [s for s in load_subscriptions() if s.get("endpoint") != sub.get("endpoint")]
        subs.append(sub)
        save_subscriptions(subs)


def remove_subscription(endpoint: str) -> None:
    with _subs_lock:
        subs = [s for s in load_subscriptions() if s.get("endpoint") != endpoint]
        save_subscriptions(subs)


# ── VAPID JWT (RFC 8292) ──────────────────────────────────────────────────────

def _make_vapid_jwt(endpoint: str, private_pem: str) -> tuple[str, str]:
    """Sign a VAPID JWT for the given push endpoint. Returns (jwt, vapid_pub_b64url)."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

    private_key = serialization.load_pem_private_key(private_pem.encode(), password=None)
    pub_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )

    parsed = urlparse(endpoint)
    aud = f"{parsed.scheme}://{parsed.netloc}"
    exp = int(time.time()) + 12 * 3600

    header = _b64url_encode(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    payload = _b64url_encode(json.dumps(
        {"aud": aud, "exp": exp, "sub": VAPID_SUBJECT}, separators=(",", ":")
    ).encode())

    signing_input = f"{header}.{payload}".encode()
    der_sig = private_key.sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der_sig)
    raw_sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")

    jwt = f"{header}.{payload}.{_b64url_encode(raw_sig)}"
    return jwt, _b64url_encode(pub_bytes)


# ── RFC 8291 payload encryption ───────────────────────────────────────────────

def _encrypt_payload(subscription: dict, plaintext: bytes) -> bytes:
    """Encrypt push payload per RFC 8291 (aes128gcm content encoding)."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.ec import ECDH
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    keys = subscription.get("keys", {})
    client_pub_bytes = _b64url_decode(keys.get("p256dh", ""))   # 65-byte uncompressed
    auth_secret = _b64url_decode(keys.get("auth", ""))           # 16 bytes

    # Load client public key from uncompressed point bytes
    x = int.from_bytes(client_pub_bytes[1:33], "big")
    y = int.from_bytes(client_pub_bytes[33:65], "big")
    client_pub = ec.EllipticCurvePublicNumbers(x, y, ec.SECP256R1()).public_key()

    # Ephemeral server key pair for this push
    server_priv = ec.generate_private_key(ec.SECP256R1())
    server_pub_bytes = server_priv.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )

    ecdh_secret = server_priv.exchange(ECDH(), client_pub)

    # RFC 8291 §3.3 key derivation
    prk_key = _hkdf_extract(auth_secret, ecdh_secret)
    key_info = b"WebPush: info\x00" + client_pub_bytes + server_pub_bytes
    ikm = _hkdf_expand(prk_key, key_info, 32)

    salt = os.urandom(16)
    prk = _hkdf_extract(salt, ikm)
    cek = _hkdf_expand(prk, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf_expand(prk, b"Content-Encoding: nonce\x00", 12)

    # RFC 8188 record: delimiter byte 0x02 marks end of content
    ciphertext = AESGCM(cek).encrypt(nonce, plaintext + b"\x02", b"")

    # RFC 8188 §2 header: salt(16) + rs(4 BE) + idlen(1) + server_pub(65) + ciphertext
    return salt + struct.pack(">I", 4096) + bytes([len(server_pub_bytes)]) + server_pub_bytes + ciphertext


# ── Public send functions ─────────────────────────────────────────────────────

def send_push(subscription: dict, payload: dict) -> bool:
    """Send a Web Push notification to one subscription. Returns True on success."""
    try:
        vapid_keys = _load_vapid_keys()
        endpoint = subscription["endpoint"]

        body = _encrypt_payload(subscription, json.dumps(payload).encode("utf-8"))
        jwt_token, pub_b64url = _make_vapid_jwt(endpoint, vapid_keys["private_pem"])

        req = urllib.request.Request(
            endpoint,
            data=body,
            method="POST",
            headers={
                "Authorization": f"vapid t={jwt_token},k={pub_b64url}",
                "Content-Type": "application/octet-stream",
                "Content-Encoding": "aes128gcm",
                "TTL": "86400",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status in (200, 201, 202)
    except urllib.error.HTTPError as exc:
        if exc.code == 410:
            remove_subscription(subscription.get("endpoint", ""))
            logger.info("Removed expired push subscription (410)")
        else:
            logger.warning("Push HTTP %s for %s", exc.code, subscription.get("endpoint", "?")[:60])
        return False
    except Exception as exc:
        logger.warning("Push failed: %s", exc)
        return False


def send_push_to_all(payload: dict) -> int:
    """Broadcast a push notification to all stored subscriptions in parallel. Returns success count."""
    subs = load_subscriptions()
    if not subs:
        return 0
    with ThreadPoolExecutor(max_workers=min(16, len(subs))) as pool:
        results = pool.map(lambda sub: send_push(sub, payload), list(subs))
    return sum(1 for ok in results if ok)


def send_push_to_user(username: str | None, payload: dict) -> int:
    """Send a push notification to just one user's subscriptions.

    *username* is None in single-user (local) mode, where every stored
    subscription belongs to the one operator, so it falls back to
    send_push_to_all's behavior. In server mode, only subscriptions tagged
    with a matching "username" (see add_subscription) are sent to.
    """
    subs = load_subscriptions()
    if username is not None:
        subs = [s for s in subs if s.get("username") == username]
    if not subs:
        return 0
    with ThreadPoolExecutor(max_workers=min(16, len(subs))) as pool:
        results = pool.map(lambda sub: send_push(sub, payload), list(subs))
    return sum(1 for ok in results if ok)
