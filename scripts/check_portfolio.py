"""Offline checks for this Markdown case study; not an application or visual test."""
import argparse
import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urlsplit

DOCUMENTS = (
    "README.md",
    "docs/ARCHITECTURE.md",
    "docs/DEMO_WALKTHROUGH.md",
    "docs/ENGINEERING_CASE_STUDY.md",
    "docs/PROJECT_STATUS.md",
    "docs/VALIDATION.md",
)
WALKTHROUGH = "docs/DEMO_WALKTHROUGH.md"
SCREENSHOTS = Path("assets/screenshots")
EXPECTED_SCREENSHOTS = 10
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# The portfolio uses simple inline Markdown links/images. This deliberately
# does not claim to parse all Markdown dialects, HTML, or reference links.
INLINE_LINK = re.compile(r"(!?)\[[^\]\n]*\]\(<?([^\s<>\)]+)>?\)")


def links(markdown):
    fence = None
    for number, line in enumerate(markdown.splitlines(), 1):
        match = re.match(r"^\s*(`{3,}|~{3,})", line)
        if match:
            marker = match.group(1)
            if fence is None:
                fence = marker
            elif marker.startswith(fence):
                fence = None
            continue
        if fence is None:
            for match in INLINE_LINK.finditer(line):
                yield number, bool(match.group(1)), match.group(2)


def local_target(root, document, url):
    parsed = urlsplit(url)
    if parsed.scheme in ("https", "http", "mailto") or url.startswith("//"):
        return None  # No external requests or availability claims.
    if parsed.scheme or parsed.netloc:
        raise ValueError("unsupported local URL scheme")
    raw = unquote(parsed.path)
    if not raw:  # Same-document anchor.
        return None
    if raw.startswith("/") or "\\" in raw or any(ord(c) < 32 for c in raw):
        raise ValueError("expected a portable relative path")
    return regular_file(root, document.parent / raw)


def portable_path(root, candidate):
    target = candidate.resolve()
    if not target.is_relative_to(root):
        raise ValueError("path leaves the repository")
    if any(parent.is_symlink() for parent in [candidate, *candidate.parents]
           if parent.is_relative_to(root)):
        raise ValueError("symlink is not a portable portfolio asset")
    return target


def regular_file(root, candidate):
    target = portable_path(root, candidate)
    if not target.is_file() or target.stat().st_size == 0:
        raise ValueError("missing or empty local file")
    return target


def validate(root):
    root = root.resolve()
    errors = []
    checked = 0
    images = Counter()
    for relative in DOCUMENTS:
        try:
            document = regular_file(root, root / relative)
            content = document.read_text(encoding="utf-8")
        except (ValueError, OSError, RuntimeError) as exc:
            errors.append(f"{relative}: required document: {exc}")
            continue
        for number, is_image, url in links(content):
            try:
                target = local_target(root, document, url)
                if target is None:
                    continue
                checked += 1
                if relative == WALKTHROUGH and is_image:
                    images[target.relative_to(root)] += 1
            except (ValueError, OSError, RuntimeError) as exc:
                errors.append(f"{relative}:{number}: {url}: {exc}")

    try:
        directory = portable_path(root, root / SCREENSHOTS)
        screenshots = sorted(p.relative_to(root) for p in directory.glob("*.png"))
    except (ValueError, OSError, RuntimeError) as exc:
        errors.append(f"{SCREENSHOTS}: {exc}")
        screenshots = []
    if len(screenshots) != EXPECTED_SCREENSHOTS:
        errors.append(f"expected {EXPECTED_SCREENSHOTS} screenshots, found {len(screenshots)}")
    for relative in screenshots:
        try:
            picture = regular_file(root, root / relative)
            with picture.open("rb") as stream:
                if stream.read(8) != PNG_SIGNATURE or picture.stat().st_size <= 8:
                    errors.append(f"{relative}: missing PNG signature or payload")
        except (ValueError, OSError, RuntimeError) as exc:
            errors.append(f"{relative}: {exc}")
        if images[relative] != 1:
            errors.append(f"{WALKTHROUGH}: expected one reference to {relative}, found {images[relative]}")
    for unexpected in images.keys() - set(screenshots):
        errors.append(f"{WALKTHROUGH}: image not in screenshot set: {unexpected}")
    return errors, checked, len(screenshots)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    errors, checked, screenshots = validate(args.root)
    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print(f"PASS: {checked} local Markdown references; {screenshots} walkthrough PNGs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
