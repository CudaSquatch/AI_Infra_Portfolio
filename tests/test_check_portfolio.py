from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.check_portfolio import DOCUMENTS, PNG_SIGNATURE, WALKTHROUGH, validate


class PortfolioChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        self.root.mkdir()
        for name in DOCUMENTS:
            self.write(name, "# Example\n")
        self.screenshots = [f"assets/screenshots/{i:02}.png" for i in range(10)]
        for name in self.screenshots:
            self.write(name, PNG_SIGNATURE + b"fixture")
        self.write(WALKTHROUGH, "\n".join(f"![Example](../{p})" for p in self.screenshots))
        self.write("README.md", "[Walkthrough](docs/DEMO_WALKTHROUGH.md)\n")

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            path.write_bytes(data)
        else:
            path.write_text(data, encoding="utf-8")

    def errors(self):
        return "\n".join(validate(self.root)[0])

    def test_complete_portfolio(self):
        self.assertEqual(validate(self.root), ([], 11, 10))

    def test_missing_relative_doc(self):
        (self.root / "docs/DEMO_WALKTHROUGH.md").unlink()
        self.assertIn("missing or empty local file", self.errors())

    def test_missing_image(self):
        (self.root / self.screenshots[0]).unlink()
        self.assertIn("expected 10 screenshots, found 9", self.errors())
        self.assertIn("missing or empty local file", self.errors())

    def test_unlinked_and_duplicate_screenshot(self):
        path = self.root / WALKTHROUGH
        path.write_text(path.read_text().replace(self.screenshots[0], self.screenshots[1]))
        result = self.errors()
        self.assertIn("found 0", result)
        self.assertIn("found 2", result)

    def test_not_png(self):
        self.write(self.screenshots[0], b"not a PNG")
        self.assertIn("missing PNG signature", self.errors())

    def test_existing_escape(self):
        (self.root.parent / "outside.md").write_text("outside")
        self.write("README.md", "[Outside](../outside.md)")
        self.assertIn("path leaves the repository", self.errors())

    def test_nonportable_root_url(self):
        self.write("README.md", "[Walkthrough](/docs/DEMO_WALKTHROUGH.md)")
        self.assertIn("portable relative path", self.errors())

    def test_ignore_external_links_fragments_and_fences(self):
        self.write("README.md", "[External](https://example.test/no-request)\n[Anchor](#heading)\n```text\n[Code](missing.md)\n```\n[Doc](docs/DEMO_WALKTHROUGH.md#heading)")
        self.assertEqual(validate(self.root), ([], 11, 10))

    def test_empty_required_document(self):
        self.write("docs/VALIDATION.md", "")
        self.assertIn("required document: missing or empty local file", self.errors())

    def test_symlink_even_to_local_file_is_rejected(self):
        (self.root / "linked.md").symlink_to(self.root / "README.md")
        self.write("README.md", "[Link](linked.md)")
        self.assertIn("symlink is not a portable", self.errors())

    def test_missing_root_fails(self):
        self.assertTrue(validate(self.root / "missing")[0])


if __name__ == "__main__":
    unittest.main()
