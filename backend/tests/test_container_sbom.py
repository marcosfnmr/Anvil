"""Structural tests for generated container SPDX inventories."""

from __future__ import annotations

import unittest
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from integration.container_sbom import IMAGES, ROOT, _base_image, _image_specs, make_spdx_document, verify


class ContainerSbomTests(unittest.TestCase):
    def test_spdx_document_describes_image_base_and_observed_packages(self) -> None:
        document = make_spdx_document(
            image_ref="anvil/modbus-tcp:ci",
            image_id="sha256:" + "a" * 64,
            base_image_ref="docker.io/library/python:3.11-slim@sha256:" + "b" * 64,
            os_packages=[("libc6:amd64", "2.36-9+deb12u10")],
            python_packages=[("PyModbus", "3.11.4")],
        )

        self.assertEqual(document["spdxVersion"], "SPDX-2.3")
        self.assertEqual(len(document["documentDescribes"]), 1)
        packages = document["packages"]
        self.assertEqual(len(packages), 4)
        self.assertIn("sha256:" + "b" * 64, {package["versionInfo"] for package in packages})
        purls = {
            ref["referenceLocator"]
            for package in packages
            for ref in package.get("externalRefs", [])
        }
        self.assertTrue(any("pkg:pypi/pymodbus@3.11.4" in purl for purl in purls))
        self.assertTrue(any("pkg:deb/debian/libc6@2.36-9%2Bdeb12u10" in purl for purl in purls))
        self.assertEqual(len(document["relationships"]), 3)
        self.assertTrue(all(item["relationshipType"] == "DEPENDS_ON" for item in document["relationships"]))

    def _write_valid_bundle(self, output_dir: Path, *, image_tag: str | None = None) -> None:
        entries = []
        for name, image_ref, dockerfile_name, lockfiles in _image_specs(image_tag):
            base_image = _base_image(ROOT / dockerfile_name)
            image_id = "sha256:" + hashlib.sha256(name.encode()).hexdigest()
            sbom_name = f"{name}.spdx.json"
            sbom = make_spdx_document(
                image_ref=image_ref,
                image_id=image_id,
                base_image_ref=base_image,
                os_packages=[],
                python_packages=[],
            )
            sbom_bytes = (json.dumps(sbom, indent=2, sort_keys=True) + "\n").encode()
            (output_dir / sbom_name).write_bytes(sbom_bytes)
            inputs = (dockerfile_name, *lockfiles)
            entries.append({
                "name": image_ref,
                "image_id": image_id,
                "platform": "linux/amd64",
                "base_image": base_image,
                "dockerfile": dockerfile_name,
                "input_sha256": {
                    relative: hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
                    for relative in inputs
                },
                "sbom": sbom_name,
                "sbom_sha256": hashlib.sha256(sbom_bytes).hexdigest(),
                "inventory_counts": {"debian_packages": 0, "python_packages": 0},
            })
        (output_dir / "provenance.json").write_text(json.dumps({
            "schema": "https://anvil.invalid/provenance/v1",
            "source": {"revision": "a" * 40},
            "images": entries,
        }), encoding="utf-8")

    def test_verifier_accepts_complete_image_sbom_provenance_bundle(self) -> None:
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)
            self._write_valid_bundle(output_dir)
            verify(output_dir)

    def test_verifier_rejects_modified_sbom(self) -> None:
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)
            self._write_valid_bundle(output_dir)
            sbom_path = output_dir / f"{IMAGES[0][0]}.spdx.json"
            sbom_path.write_text(sbom_path.read_text(encoding="utf-8") + " ", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SBOM hash mismatch"):
                verify(output_dir)

    def test_verifier_rejects_source_hash_that_does_not_match_checkout(self) -> None:
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)
            self._write_valid_bundle(output_dir)
            manifest_path = output_dir / "provenance.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["images"][0]["input_sha256"][IMAGES[0][2]] = "0" * 64
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Source hash mismatch"):
                verify(output_dir)

    def test_verifier_supports_isolated_local_image_tag(self) -> None:
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)
            self._write_valid_bundle(output_dir, image_tag="codex-local-20261019")
            verify(output_dir, image_tag="codex-local-20261019")
            with self.assertRaisesRegex(ValueError, "Unexpected image reference"):
                verify(output_dir)

    def test_image_tag_rejects_invalid_docker_reference_suffix(self) -> None:
        with self.assertRaisesRegex(ValueError, "Docker's lowercase tag format"):
            _image_specs("Anvil Local")


if __name__ == "__main__":
    unittest.main()
