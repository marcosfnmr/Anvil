"""Keep the SRS traceability matrix complete as requirements evolve."""

from __future__ import annotations

import re
import unittest
from pathlib import Path
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[2]
MATRIX = ROOT / "docs" / "SRS_TRACEABILITY.md"
SOURCE_SRS = ROOT / "docs" / "SRS_REQUIREMENTS_v1.md"


def _expand_requirement_cell(cell: str) -> set[str]:
    """Expand identifiers and compact ranges from a matrix requirement cell."""
    covered: set[str] = set()
    for prefix, first, last in re.findall(
        r"\b(RF|RNF|RT|IF|DT|CA|SU)-(\d{2})(?:\.\.(\d{2}))?\b", cell
    ):
        start = int(first)
        end = int(last or first)
        if end < start:
            raise AssertionError(f"Invalid descending requirement range: {prefix}-{first}..{last}")
        covered.update(f"{prefix}-{number:02d}" for number in range(start, end + 1))
    return covered


class SrsTraceabilityTests(unittest.TestCase):
    def test_requirement_matrix_covers_every_identifier_in_the_source_srs(self) -> None:
        source_srs = SOURCE_SRS.read_text(encoding="utf-8")
        expected = set(re.findall(r"\*\*((?:RF|RNF|RT|IF|DT|CA|SU)-\d{2})\*\*", source_srs))
        self.assertEqual(len(expected), 84, "Update the source version/count note when the SRS changes")
        source = MATRIX.read_text(encoding="utf-8")

        # Count rows that pair requirement identifiers with an explicit status;
        # priority and evidence tables do not have a status in the second cell.
        mapped: set[str] = set()
        for line in source.splitlines():
            if not line.startswith("|"):
                continue
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if len(cells) >= 2 and cells[1].startswith(("Hecho", "Parcial", "Futuro", "Procedimiento requerido")):
                mapped.update(_expand_requirement_cell(cells[0]))

        self.assertEqual(expected - mapped, set(), "SRS identifiers without a primary matrix row")
        self.assertEqual(mapped - expected, set(), "Unexpected identifiers in primary SRS matrix")

        declared = re.search(r"matriz incluya los (\d+):", source)
        self.assertIsNotNone(declared, "Document the source SRS identifier count")
        self.assertEqual(int(declared.group(1)), len(expected))

    def test_backticked_unit_test_evidence_resolves_to_a_test_file_or_method(self) -> None:
        source = MATRIX.read_text(encoding="utf-8")
        test_files = [
            path
            for directory in (ROOT / "backend" / "tests", ROOT / "plc" / "tests",
                              ROOT / "docker_proxy" / "tests")
            for path in directory.glob("test_*.py")
        ]
        module_names = {path.stem for path in test_files}
        test_sources = [path.read_text(encoding="utf-8") for path in test_files]
        references = set(re.findall(r"`([^`]+)`", source))
        identifiers = {
            identifier
            for reference in references
            for identifier in re.findall(r"\btest_[a-zA-Z0-9_]+\b", reference)
        }
        missing = sorted(
            identifier for identifier in identifiers
            if identifier not in module_names
            and not any(re.search(rf"\bdef\s+{re.escape(identifier)}\s*\(", text)
                        for text in test_sources)
        )
        self.assertEqual(missing, [], "Backticked unit-test evidence no longer resolves")

    def test_local_evidence_links_resolve_to_repository_files(self) -> None:
        source = MATRIX.read_text(encoding="utf-8")
        broken: list[str] = []
        for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", source):
            target = target.strip().strip("<>").split("#", 1)[0].split("?", 1)[0]
            if not target or target.startswith(("http://", "https://", "mailto:", "codex:")):
                continue
            path = (MATRIX.parent / unquote(target)).resolve()
            if not path.is_relative_to(ROOT) or not path.is_file():
                broken.append(target)
        self.assertEqual(broken, [], "Broken or out-of-repository local evidence links")


if __name__ == "__main__":
    unittest.main()
