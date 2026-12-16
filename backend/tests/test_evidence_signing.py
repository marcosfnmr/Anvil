from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
import sys
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from integration.evidence_signing import (
    EvidenceSignatureError,
    key_id,
    read_signature_file,
    sign_manifest_sha256,
    verify_manifest_signature,
)
from integration.sign_evidence_bundle import generate_keypair, sign_bundle, verify_bundle


def _bundle(path: Path, payload: bytes = b'{"event":"test"}\n') -> str:
    manifest = {
        "format": "anvil-scenario-evidence",
        "schema_version": 1,
        "integrity": {"algorithm": "sha256", "files": [{
            "path": "audit/events.jsonl", "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }]},
    }
    encoded = json.dumps(manifest).encode()
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("audit/events.jsonl", payload)
        archive.writestr("manifest.json", encoded)
    return hashlib.sha256(encoded).hexdigest()


class EvidenceSigningTests(unittest.TestCase):
    def test_detached_signature_requires_the_trusted_matching_public_key(self):
        private = Ed25519PrivateKey.generate()
        manifest_hash = "a" * 64
        signature = sign_manifest_sha256(manifest_hash, private)
        verified = verify_manifest_signature(
            signature, manifest_sha256=manifest_hash,
            trusted_public_key=private.public_key(),
        )
        self.assertTrue(verified["valid"])
        self.assertEqual(verified["key_id"], key_id(private.public_key()))
        with self.assertRaisesRegex(EvidenceSignatureError, "trusted public key"):
            verify_manifest_signature(
                signature, manifest_sha256=manifest_hash,
                trusted_public_key=Ed25519PrivateKey.generate().public_key(),
            )
        with self.assertRaisesRegex(EvidenceSignatureError, "manifest hash"):
            verify_manifest_signature(
                signature, manifest_sha256="b" * 64,
                trusted_public_key=private.public_key(),
            )

    def test_signature_rejects_noncanonical_or_invalid_signature_data(self):
        private = Ed25519PrivateKey.generate()
        signature = sign_manifest_sha256("c" * 64, private)
        signature["signature"] = "%%%"
        with self.assertRaisesRegex(EvidenceSignatureError, "verification failed"):
            verify_manifest_signature(
                signature, manifest_sha256="c" * 64,
                trusted_public_key=private.public_key(),
            )
        malformed = sign_manifest_sha256("c" * 64, private)
        malformed["unknown"] = "field"
        with self.assertRaisesRegex(EvidenceSignatureError, "fields"):
            verify_manifest_signature(
                malformed, manifest_sha256="c" * 64,
                trusted_public_key=private.public_key(),
            )

    def test_keygen_creates_encrypted_private_key_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as temporary:
            private_path = Path(temporary) / "signing-private.pem"
            public_path = Path(temporary) / "trusted-public.pem"
            with patch("integration.sign_evidence_bundle.getpass.getpass",
                       side_effect=["correct horse battery staple", "correct horse battery staple"]):
                created = generate_keypair(private_path, public_path)
            self.assertTrue(private_path.read_bytes().startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY-----"))
            self.assertEqual(created["key_id"], key_id(serialization.load_pem_public_key(public_path.read_bytes())))
            self.assertEqual(private_path.stat().st_mode & 0o777, 0o600)
            with patch("integration.sign_evidence_bundle.getpass.getpass",
                       side_effect=["correct horse battery staple", "correct horse battery staple"]):
                with self.assertRaises(FileExistsError):
                    generate_keypair(private_path, Path(temporary) / "another-public.pem")

    def test_end_to_end_sign_verify_detects_zip_tampering_and_wrong_key(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            bundle = folder / "evidence.zip"
            manifest_hash = _bundle(bundle)
            private = Ed25519PrivateKey.generate()
            private_path = folder / "private.pem"
            public_path = folder / "public.pem"
            signature_path = folder / "evidence.zip.sig.json"
            private_path.write_bytes(private.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ))
            public_path.write_bytes(private.public_key().public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
            ))
            self.assertEqual(sign_bundle(bundle, private_path, signature_path)["manifest_sha256"], manifest_hash)
            self.assertEqual(verify_bundle(bundle, signature_path, public_path)["checked_files"], 1)
            with self.assertRaises(FileExistsError):
                sign_bundle(bundle, private_path, signature_path)
            with zipfile.ZipFile(bundle, "r") as archive:
                manifest = archive.read("manifest.json")
            with zipfile.ZipFile(bundle, "w") as archive:
                archive.writestr("audit/events.jsonl", b'{"event":"tampered"}\n')
                archive.writestr("manifest.json", manifest)
            with self.assertRaisesRegex(EvidenceSignatureError, "integrity check failed"):
                verify_bundle(bundle, signature_path, public_path)
            _bundle(bundle)
            with zipfile.ZipFile(bundle, "r") as archive:
                altered_manifest = json.loads(archive.read("manifest.json"))
                events = archive.read("audit/events.jsonl")
            altered_manifest["scenario_name"] = "replaced manifest"
            with zipfile.ZipFile(bundle, "w") as archive:
                archive.writestr("audit/events.jsonl", events)
                archive.writestr("manifest.json", json.dumps(altered_manifest))
            with self.assertRaisesRegex(EvidenceSignatureError, "manifest hash"):
                verify_bundle(bundle, signature_path, public_path)

    def test_encrypted_keygen_sign_and_verify_work_without_passing_password_in_arguments(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            bundle = folder / "evidence.zip"
            _bundle(bundle)
            private_path = folder / "private.pem"
            public_path = folder / "public.pem"
            signature_path = folder / "signature.json"
            password = "another secure phrase 2026"
            with patch("integration.sign_evidence_bundle.getpass.getpass",
                       side_effect=[password, password]):
                generate_keypair(private_path, public_path)
            with patch("integration.sign_evidence_bundle.getpass.getpass", return_value=password):
                sign_bundle(bundle, private_path, signature_path)
            self.assertTrue(verify_bundle(bundle, signature_path, public_path)["valid"])

    def test_signature_sidecar_rejects_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as temporary:
            sidecar = Path(temporary) / "signature.json"
            sidecar.write_text('{"format":"a","format":"b"}', encoding="utf-8")
            with self.assertRaisesRegex(EvidenceSignatureError, "duplicate"):
                read_signature_file(sidecar)
            sidecar.write_bytes(b" " * (16 * 1024 + 1))
            with self.assertRaisesRegex(EvidenceSignatureError, "size limit"):
                read_signature_file(sidecar)


if __name__ == "__main__":
    unittest.main()
