import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from core import push


class VapidKeyTests(unittest.TestCase):
    def test_generates_and_persists_keys(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            vapid_file = Path(temp_dir) / "vapid_keys.json"
            with patch.object(push, "_VAPID_FILE", vapid_file), \
                 patch.object(push, "DATA_DIR", Path(temp_dir)):
                keys = push._load_vapid_keys()
                self.assertIn("private_pem", keys)
                self.assertIn("public_b64url", keys)
                self.assertTrue(vapid_file.exists())

                # second call must reuse the persisted key pair, not regenerate
                keys_again = push._load_vapid_keys()
                self.assertEqual(keys, keys_again)

    def test_regenerates_on_corrupt_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            vapid_file = Path(temp_dir) / "vapid_keys.json"
            vapid_file.write_text("not valid json", encoding="utf-8")
            with patch.object(push, "_VAPID_FILE", vapid_file), \
                 patch.object(push, "DATA_DIR", Path(temp_dir)):
                keys = push._load_vapid_keys()
                self.assertIn("private_pem", keys)

    def test_get_vapid_public_key_is_b64url(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            vapid_file = Path(temp_dir) / "vapid_keys.json"
            with patch.object(push, "_VAPID_FILE", vapid_file), \
                 patch.object(push, "DATA_DIR", Path(temp_dir)):
                pub = push.get_vapid_public_key()
                self.assertNotIn("=", pub)
                self.assertNotIn("+", pub)
                self.assertNotIn("/", pub)


class SubscriptionStorageTests(unittest.TestCase):
    def _patched(self, temp_dir):
        return patch.object(push, "_SUBS_FILE", Path(temp_dir) / "push_subscriptions.json"), \
            patch.object(push, "DATA_DIR", Path(temp_dir))

    def test_add_subscription_persists(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            p1, p2 = self._patched(temp_dir)
            with p1, p2:
                push.add_subscription({"endpoint": "https://push.example.com/a", "keys": {}})
                subs = push.load_subscriptions()
                self.assertEqual(len(subs), 1)
                self.assertEqual(subs[0]["endpoint"], "https://push.example.com/a")

    def test_add_subscription_dedupes_by_endpoint(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            p1, p2 = self._patched(temp_dir)
            with p1, p2:
                push.add_subscription({"endpoint": "https://push.example.com/a", "keys": {"auth": "1"}})
                push.add_subscription({"endpoint": "https://push.example.com/a", "keys": {"auth": "2"}})
                subs = push.load_subscriptions()
                self.assertEqual(len(subs), 1)
                self.assertEqual(subs[0]["keys"]["auth"], "2")

    def test_remove_subscription(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            p1, p2 = self._patched(temp_dir)
            with p1, p2:
                push.add_subscription({"endpoint": "https://push.example.com/a", "keys": {}})
                push.add_subscription({"endpoint": "https://push.example.com/b", "keys": {}})
                push.remove_subscription("https://push.example.com/a")
                subs = push.load_subscriptions()
                self.assertEqual([s["endpoint"] for s in subs], ["https://push.example.com/b"])

    def test_load_subscriptions_returns_empty_list_when_missing(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            p1, p2 = self._patched(temp_dir)
            with p1, p2:
                self.assertEqual(push.load_subscriptions(), [])

    def test_load_subscriptions_returns_empty_list_on_corrupt_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            subs_file = Path(temp_dir) / "push_subscriptions.json"
            subs_file.write_text("{not json", encoding="utf-8")
            with patch.object(push, "_SUBS_FILE", subs_file), patch.object(push, "DATA_DIR", Path(temp_dir)):
                self.assertEqual(push.load_subscriptions(), [])


class VapidJwtTests(unittest.TestCase):
    def test_jwt_has_three_parts_and_valid_signature(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
        from cryptography.hazmat.primitives import hashes, serialization

        private_key = ec.generate_private_key(ec.SECP256R1())
        priv_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode()

        jwt, pub_b64url = push._make_vapid_jwt("https://push.example.com/abc", priv_pem)
        header, payload, sig = jwt.split(".")
        self.assertTrue(header and payload and sig)

        decoded_payload = json.loads(push._b64url_decode(payload))
        self.assertEqual(decoded_payload["aud"], "https://push.example.com")
        self.assertIn("exp", decoded_payload)
        self.assertEqual(decoded_payload["sub"], push.VAPID_SUBJECT)

        raw_sig = push._b64url_decode(sig)
        r = int.from_bytes(raw_sig[:32], "big")
        s = int.from_bytes(raw_sig[32:], "big")
        der_sig = encode_dss_signature(r, s)
        # Re-verifying with the same private key's public key must not raise.
        private_key.public_key().verify(der_sig, f"{header}.{payload}".encode(), ec.ECDSA(hashes.SHA256()))


class EncryptPayloadTests(unittest.TestCase):
    def test_encrypted_payload_round_trips(self):
        """Encrypt with push._encrypt_payload, decrypt manually per RFC 8291/8188
        using a fake client keypair, and verify the plaintext comes back out."""
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.ec import ECDH
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        import os

        client_priv = ec.generate_private_key(ec.SECP256R1())
        client_pub_bytes = client_priv.public_key().public_bytes(
            encoding=serialization.Encoding.X962,
            format=serialization.PublicFormat.UncompressedPoint,
        )
        auth_secret = os.urandom(16)

        subscription = {
            "endpoint": "https://push.example.com/abc",
            "keys": {
                "p256dh": push._b64url_encode(client_pub_bytes),
                "auth": push._b64url_encode(auth_secret),
            },
        }
        plaintext = b'{"title":"hello"}'
        encrypted = push._encrypt_payload(subscription, plaintext)

        salt = encrypted[:16]
        idlen = encrypted[20]
        server_pub_bytes = encrypted[21:21 + idlen]
        ciphertext = encrypted[21 + idlen:]

        x = int.from_bytes(server_pub_bytes[1:33], "big")
        y = int.from_bytes(server_pub_bytes[33:65], "big")
        server_pub = ec.EllipticCurvePublicNumbers(x, y, ec.SECP256R1()).public_key()

        ecdh_secret = client_priv.exchange(ECDH(), server_pub)
        prk_key = push._hkdf_extract(auth_secret, ecdh_secret)
        key_info = b"WebPush: info\x00" + client_pub_bytes + server_pub_bytes
        ikm = push._hkdf_expand(prk_key, key_info, 32)

        prk = push._hkdf_extract(salt, ikm)
        cek = push._hkdf_expand(prk, b"Content-Encoding: aes128gcm\x00", 16)
        nonce = push._hkdf_expand(prk, b"Content-Encoding: nonce\x00", 12)

        decrypted = AESGCM(cek).decrypt(nonce, ciphertext, b"")
        self.assertEqual(decrypted, plaintext + b"\x02")


class SendPushTests(unittest.TestCase):
    def test_send_push_removes_subscription_on_410(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            subs_file = Path(temp_dir) / "push_subscriptions.json"
            vapid_file = Path(temp_dir) / "vapid_keys.json"
            subscription = {
                "endpoint": "https://push.example.com/gone",
                "keys": {"p256dh": "x", "auth": "y"},
            }
            with patch.object(push, "_SUBS_FILE", subs_file), \
                 patch.object(push, "_VAPID_FILE", vapid_file), \
                 patch.object(push, "DATA_DIR", Path(temp_dir)):
                push.add_subscription(subscription)

                err = urllib.error.HTTPError(subscription["endpoint"], 410, "Gone", {}, None)
                with patch.object(push, "_encrypt_payload", return_value=b"x"), \
                     patch.object(push, "_make_vapid_jwt", return_value=("jwt", "pub")), \
                     patch("urllib.request.urlopen", side_effect=err):
                    result = push.send_push(subscription, {"title": "hi"})

                self.assertFalse(result)
                self.assertEqual(push.load_subscriptions(), [])

    def test_send_push_returns_false_on_other_http_error_without_removing(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            subs_file = Path(temp_dir) / "push_subscriptions.json"
            vapid_file = Path(temp_dir) / "vapid_keys.json"
            subscription = {
                "endpoint": "https://push.example.com/server-error",
                "keys": {"p256dh": "x", "auth": "y"},
            }
            with patch.object(push, "_SUBS_FILE", subs_file), \
                 patch.object(push, "_VAPID_FILE", vapid_file), \
                 patch.object(push, "DATA_DIR", Path(temp_dir)):
                push.add_subscription(subscription)

                err = urllib.error.HTTPError(subscription["endpoint"], 500, "Server Error", {}, None)
                with patch.object(push, "_encrypt_payload", return_value=b"x"), \
                     patch.object(push, "_make_vapid_jwt", return_value=("jwt", "pub")), \
                     patch("urllib.request.urlopen", side_effect=err):
                    result = push.send_push(subscription, {"title": "hi"})

                self.assertFalse(result)
                self.assertEqual(len(push.load_subscriptions()), 1)

    def test_send_push_to_all_counts_successes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            subs_file = Path(temp_dir) / "push_subscriptions.json"
            with patch.object(push, "_SUBS_FILE", subs_file), patch.object(push, "DATA_DIR", Path(temp_dir)):
                push.add_subscription({"endpoint": "https://push.example.com/a", "keys": {}})
                push.add_subscription({"endpoint": "https://push.example.com/b", "keys": {}})

                with patch.object(push, "send_push", side_effect=[True, False]):
                    count = push.send_push_to_all({"title": "hi"})

                self.assertEqual(count, 1)

    def test_send_push_to_all_returns_zero_with_no_subscriptions(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            subs_file = Path(temp_dir) / "push_subscriptions.json"
            with patch.object(push, "_SUBS_FILE", subs_file), patch.object(push, "DATA_DIR", Path(temp_dir)):
                self.assertEqual(push.send_push_to_all({"title": "hi"}), 0)


if __name__ == "__main__":
    unittest.main()
