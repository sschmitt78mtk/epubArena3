"""
Unit tests for the Extractor._chapter2title() method in collect.py.
No real epub files are used - a lightweight stub chapter supplies the body HTML.
Run with:  python -m pytest tests/test_extractor.py -v
"""

import sys
from pathlib import Path

# Ensure project root is on sys.path so imports work from the tests/ directory
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collect import Extractor


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class _StubChapter:
    """Minimal stand-in for an ebooklib document (only what _chapter2title uses)."""

    def __init__(self, body: str, name: str = "chap1.xhtml"):
        self._body = body
        self._name = name

    def get_body_content(self) -> bytes:
        return self._body.encode("utf-8")

    def get_name(self) -> str:
        return self._name


def _title(body: str) -> str:
    """Return the chapter title _chapter2title derives for the given body HTML."""
    extractor = Extractor("unused.epub")
    return extractor._chapter2title(_StubChapter(body))


# ===========================================================================
# 1. Headings outside of tables (existing behaviour kept)
# ===========================================================================

class TestChapterTitle:
    def test_single_h1_is_used(self):
        assert _title("<h1>Real Title</h1><p>body text</p>") == "Real Title"

    def test_two_h1_are_joined(self):
        assert _title("<h1>Part A</h1><p>x</p><h1>Part B</h1>") == "Part A - Part B"

    def test_only_first_two_h1_are_used(self):
        assert _title("<h1>A</h1><h1>B</h1><h1>C</h1>") == "A - B"

    def test_no_heading_falls_back_to_chapter_name(self):
        assert _title("<p>body without headings</p>") == "chap1.xhtml"

    def test_h2_is_not_a_chapter_title(self):
        assert _title("<h2>Sub Header</h2>") == "chap1.xhtml"


# ===========================================================================
# 2. Headings inside a table are ignored
# ===========================================================================

class TestChapterTitleIgnoresTableHeadings:
    def test_table_only_h1_yields_no_title(self):
        """A chapter whose only h1 lives inside a table has no chapter title."""
        body = "<table><tr><td><h1>Table Head</h1>Cell</td></tr></table>"
        assert _title(body) == "chap1.xhtml"

    def test_table_h1_is_skipped_for_the_real_h1(self):
        """A table h1 before a real h1 must not win - the real h1 is the title."""
        body = ("<table><tr><td><h1>Table Head</h1></td></tr></table>"
                "<h1>Chapter Title</h1>")
        assert _title(body) == "Chapter Title"

    def test_second_h1_outside_table_completes_the_title(self):
        """Both title parts come from headings that are not inside a table."""
        body = ("<h1>Chapter Title</h1>"
                "<table><tr><td><h1>Table Head</h1></td></tr></table>"
                "<h1>Section Two</h1>")
        assert _title(body) == "Chapter Title - Section Two"
