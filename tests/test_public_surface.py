"""The public pages, their figure and their quoted outputs agree with the code."""

import contextlib
import io
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from urllib.parse import unquote

from examples import execution_costs, offline_reconciliation, temporal_validation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import render_offline_examples as figure  # noqa: E402

PUBLIC_PAGES = (
    "README.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "docs/PUBLIC_QUICKSTART.md",
    "docs/PUBLIC_RELEASE_PROVENANCE.md",
    "docs/REPOSITORY_MAP.md",
    "docs/UNITS_AND_METRICS.md",
)
SVG = "{http://www.w3.org/2000/svg}"
FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
LINK = re.compile(r"\]\(([^()\s]+)\)")
HEADING = re.compile(r"^#{1,6} +(.+?) *$", re.MULTILINE)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def anchors(text: str) -> set[str]:
    """GitHub heading anchors for the plain headings used in this repository."""
    found: set[str] = set()
    for title in HEADING.findall(FENCE.sub("", text)):
        title = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", title)
        base = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        slug, suffix = base, 0
        while slug in found:
            suffix += 1
            slug = f"{base}-{suffix}"
        found.add(slug)
    return found


class PublicPageTests(unittest.TestCase):
    def test_relative_links_and_anchors_resolve(self):
        broken = []
        for page in PUBLIC_PAGES:
            source = ROOT / page
            for target in LINK.findall(FENCE.sub("", read(source))):
                if re.match(r"[a-z][a-z+.-]*:", target):
                    continue
                path, _, anchor = unquote(target).partition("#")
                resolved = (source.parent / path).resolve() if path else source
                if not resolved.is_relative_to(ROOT) or not resolved.exists():
                    broken.append(f"{page}: {target}")
                elif anchor and anchor not in anchors(read(resolved)):
                    broken.append(f"{page}: {target} (anchor)")
        self.assertEqual(broken, [])

    def test_quickstart_quotes_the_real_example_output(self):
        quickstart = read(ROOT / "docs/PUBLIC_QUICKSTART.md")
        for example in (execution_costs, temporal_validation, offline_reconciliation):
            with self.subTest(example=example.__name__):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    example.main()
                self.assertIn(f"```text\n{output.getvalue()}```", quickstart)


class FigureTests(unittest.TestCase):
    def test_published_figure_matches_the_examples(self):
        self.assertTrue(
            figure.is_current(figure.FIGURE),
            "run: python scripts/render_offline_examples.py",
        )

    def test_check_detects_a_changed_value(self):
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / "figure.svg"
            text = figure.render()
            self.assertIn("4.00 + 0.80 = 4.80", text)
            copy.write_bytes(text.replace("= 4.80", "= 4.90").encode("utf-8"))
            command = [sys.executable, figure.__file__, "--check", str(copy)]
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 1)
            with contextlib.redirect_stdout(io.StringIO()):
                figure.main([str(copy)])
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)

    def test_svg_assets_are_static_and_described(self):
        for path in sorted((ROOT / "docs/assets").glob("*.svg")):
            with self.subTest(asset=path.name):
                root = ElementTree.fromstring(path.read_bytes())
                self.assertTrue(root.findtext(f"{SVG}title"))
                self.assertTrue(root.findtext(f"{SVG}desc"))
                for node in root.iter():
                    self.assertNotIn(
                        node.tag, {f"{SVG}{name}" for name in ("script", "foreignObject", "image")}
                    )
                    for name, value in node.attrib.items():
                        name = name.rpartition("}")[2].lower()
                        self.assertFalse(name.startswith("on"), name)
                        self.assertFalse(name == "href" and not value.startswith("#"), value)


if __name__ == "__main__":
    unittest.main()
