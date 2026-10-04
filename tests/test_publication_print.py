"""
Unit tests for the printable side-by-side comparison (change: printable-side-by-side).

Two subjects are covered:
1. `templates/defaultsbs.css` - the print rules that every published comparison file
   inlines: page orientation derived from the visible columns, hidden comparison
   controls, a border-less table with a separator between visible columns, a compact
   type scale and break rules that keep key blocks together. The style sheet is read
   the way the publication reads it (`Publication._loadcss`).
2. `Publication.genHTML_SideBySide` - the print-only heading row, the print-only
   column labels, the well-formed metadata row and the unchanged on-screen output.
Run with:  python -m pytest tests/test_publication_print.py -v
"""

import re
import sys
from pathlib import Path

import pytest

# Ensure project root is on sys.path so imports work from the tests/ directory
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # imported first: bootstraps the config <-> prompts import cycle
import store
from store import Chunk, Mainstore, Publication, Translation


SUBPATH_CSS = 'templates/defaultsbs.css'


# ===========================================================================
# Helpers - reading the style sheet and the print block
# ===========================================================================

def _stylesheet() -> str:
    """The style sheet as the publication inlines it into the comparison file."""
    return Publication(Mainstore('book.epub'))._loadcss(SUBPATH_CSS)


def _print_block(css: str | None = None) -> str:
    """Return the text of the `@media print` block, or '' when there is none."""
    css = _stylesheet() if css is None else css
    start = css.find('@media print')
    if start == -1:
        return ''
    depth = 0
    for index in range(start, len(css)):
        if css[index] == '{':
            depth += 1
        elif css[index] == '}':
            depth -= 1
            if depth == 0:
                return css[start:index + 1]
    return css[start:]


def _without_print_block(css: str | None = None) -> str:
    """Everything of the style sheet that stays in effect on screen."""
    css = _stylesheet() if css is None else css
    return css.replace(_print_block(css), '')


def _print_rules() -> list[tuple[str, str]]:
    """(selector, declarations) of every top-level rule inside the print block."""
    block = _print_block()
    if not block:
        return []
    body = block[block.find('{') + 1:block.rfind('}')]
    body = re.sub(r'/\*.*?\*/', ' ', body, flags=re.DOTALL)  # comments are not selectors
    return [(re.sub(r'\s+', ' ', match.group(1)).strip(), match.group(2).strip())
            for match in re.finditer(r'([^{}]+)\{([^{}]*)\}', body)]


def _print_declarations(selector: str) -> str:
    """All print declarations of a selector (whitespace-insensitive, merged)."""
    wanted = re.sub(r'\s+', ' ', selector).strip()
    return '; '.join(declarations for sel, declarations in _print_rules()
                     if re.sub(r'\s+', ' ', sel) == wanted)


def _orientation_guard() -> str:
    """Selector of the :has()-guarded rule that switches the printed page to landscape."""
    match = re.search(r'([^\n{}]*:has\([^\n{}]*\)[^\n{}]*)\{[^}]*page:\s*sbs-landscape', _print_block())
    assert match, 'no :has()-guarded rule sets page: sbs-landscape'
    return match.group(1).strip()


# ===========================================================================
# 1.1 The style sheet the tests read
# ===========================================================================

class TestPrintStylesheetSource:
    def test_stylesheet_is_read_through_the_publication(self):
        css = _stylesheet()
        assert '#translationstable' in css
        assert 'table-layout: fixed' in css

    def test_screen_still_hides_deselected_columns(self):
        assert re.search(r'\.hidden\s*\{\s*display:\s*none', _without_print_block())

    def test_screen_keeps_the_on_screen_image_sizes(self):
        outside = _without_print_block()
        assert 'max-height: 50vh' in outside
        assert 'max-width: 80vw' in outside

    def test_print_rules_are_isolated_in_their_own_block(self):
        if '@media print' in _stylesheet():
            assert _print_block().startswith('@media print')
        else:
            assert _print_block() == ''


# ===========================================================================
# 1.2 Page orientation from the visible columns
# ===========================================================================

class TestPrintPageOrientation:
    def test_print_block_declares_the_portrait_default(self):
        assert _print_block().startswith('@media print')
        assert re.search(r'@page\s*\{[^}]*size:\s*portrait', _print_block())

    def test_landscape_is_a_named_page(self):
        assert re.search(r'@page\s+sbs-landscape\s*\{[^}]*size:\s*landscape', _print_block())

    def test_only_the_orientation_is_set_never_a_paper_length(self):
        page_rules = [rule for rule in _print_rules() if rule[0].startswith('@page')]
        assert page_rules
        for selector, declarations in page_rules:
            size = re.search(r'size:\s*([^;]+)', declarations)
            assert size, f'{selector} declares no size'
            assert size.group(1).strip() in ('portrait', 'landscape')

    def test_two_visible_columns_select_the_landscape_page(self):
        assert 'page: sbs-landscape' in _print_block()
        assert ':has(' in _orientation_guard()

    def test_guard_needs_a_visible_column_after_another_visible_column(self):
        """`Original` unchecked leaves one visible column (column 2) and must stay portrait.

        A `nth-child(n+2)` guard would still match that remaining second cell and print
        it landscape, so the guard asks for a visible cell followed by another visible
        cell - which is true exactly when two or more columns are visible.
        """
        guard = _orientation_guard()
        inner = re.search(r':has\((.*)\)', guard).group(1)
        assert 'nth-child' not in inner
        assert '~' in inner
        assert inner.count(':not(.hidden)') == 2
        assert 'td.translation' in inner


# ===========================================================================
# 1.3 The @media print block
# ===========================================================================

class TestPrintMediaBlock:
    def test_comparison_controls_are_not_printed(self):
        assert 'display: none' in _print_declarations('.navbar, .controls')

    def test_navigation_hiding_is_inside_the_print_block_only(self):
        assert not re.search(r'\.navbar[^{}]*\{[^}]*display:\s*none', _without_print_block())

    def test_table_and_cells_lose_their_borders(self):
        declarations = _print_declarations(
            '#translationstable, #translationstable td, #translationstable th')
        assert 'border: none' in declarations

    def test_border_removal_is_inside_the_print_block_only(self):
        """The screen view keeps its borders (the `border="1"` table attribute)."""
        assert not re.search(r'border:\s*none', _without_print_block())

    def test_visible_neighbours_get_a_separator(self):
        declarations = _print_declarations(
            'td.translation:not(.hidden) + td.translation:not(.hidden)')
        assert 'border-left' in declarations

    def test_printed_type_is_smaller_than_on_screen(self):
        font_size = re.search(r'font-size:\s*([\d.]+)pt', _print_declarations('body'))
        assert font_size, 'the print block sets no body font size'
        assert float(font_size.group(1)) < 12

    def test_paragraph_spacing_is_tighter_than_on_screen(self):
        margin = re.search(r'margin-top:\s*([\d.]+)em', _print_declarations('p'))
        assert margin, 'the print block sets no paragraph margin'
        assert float(margin.group(1)) < 0.5

    def test_images_are_capped_to_the_sheet(self):
        declarations = _print_declarations('img')
        assert 'max-width' in declarations
        assert 'max-height' in declarations

    def test_break_rules_keep_blocks_together(self):
        declarations = _print_declarations('tr.imagerow, tr.headingrow-print, .etable, .etable table')
        assert 'break-inside: avoid' in declarations


# ===========================================================================
# 1.4 Print-only rows: hidden on screen, revealed by the print rules
# ===========================================================================

class TestPrintOnlyRows:
    def test_print_only_rows_are_hidden_on_screen(self):
        assert re.search(r'tr\.headingrow-print\s*,\s*thead\.printhead\s*\{\s*display:\s*none',
                         _without_print_block())

    def test_print_only_rows_are_revealed_at_row_level(self):
        assert 'display: table-row' in _print_declarations('tr.headingrow-print')
        assert 'display: table-header-group' in _print_declarations('thead.printhead')

    def test_merged_heading_row_is_hidden_in_print(self):
        assert 'display: none' in _print_declarations('tr.headingrow')

    def test_no_cell_level_display_rule_inside_the_print_block(self):
        """A `td.<class>` display rule (0,1,1) would out-specify `.hidden` (0,1,0)
        and print the cells of a deselected column."""
        offenders = [selector for selector, declarations in _print_rules()
                     if re.search(r'\btd\b', selector) and 'display' in declarations]
        assert offenders == []


# ===========================================================================
# 1.4b Heading scale: one big first line, small remainder
# ===========================================================================

class TestPrintHeadingScale:
    """A wrapped printed heading keeps only its first line big (CSS only, no markup change)."""

    HEADING_CELLS = ('tr.headingrow-print > td.translation > h1, '
                     'tr.headingrow-print > td.translation > h2, '
                     'tr.headingrow-print > td.translation > h3')

    def test_lines_after_the_first_print_at_body_size(self):
        assert 'font-size: 1em' in _print_declarations(self.HEADING_CELLS)

    def test_heading_line_height_is_unitless(self):
        declarations = _print_declarations(self.HEADING_CELLS)
        line_height = re.search(r'line-height:\s*([^;]+)', declarations)
        assert line_height, 'the heading cells declare no line-height'
        assert re.fullmatch(r'[\d.]+', line_height.group(1).strip()), line_height.group(1)

    def test_first_line_keeps_the_size_of_its_heading_level(self):
        for level, factor in (('h1', '2em'), ('h2', '1.5em'), ('h3', '1.17em')):
            declarations = _print_declarations(
                f'tr.headingrow-print > td.translation > {level}::first-line')
            assert f'font-size: {factor}' in declarations, level

    def test_first_line_is_larger_than_the_remaining_lines(self):
        rest = float(re.search(r'font-size:\s*([\d.]+)em',
                               _print_declarations(self.HEADING_CELLS)).group(1))
        for level in ('h1', 'h2', 'h3'):
            first_line = _print_declarations(
                f'tr.headingrow-print > td.translation > {level}::first-line')
            assert float(re.search(r'font-size:\s*([\d.]+)em', first_line).group(1)) > rest

    def test_heading_scale_is_print_only(self):
        outside = _without_print_block()
        assert '::first-line' not in outside
        assert 'headingrow-print' in outside  # the screen-hide rule stays

    def test_heading_text_is_still_rendered_inside_the_heading_element(self, comparison_file):
        """The scale needs the heading element as a block container - not the table cell."""
        print_row = _rows(comparison_file, 'headingrow-print')[0]
        assert re.search(r'<td class="translation"><h[1-6]>[^<]+</h[1-6]></td>', print_row)

# ===========================================================================
# 1.5 Chunk ids stay visible, the metadata row is hidden
# ===========================================================================

class TestPrintedChunkIdsAndMetadataRow:
    def test_no_print_rule_targets_the_chunk_id_markers(self):
        offenders = [selector for selector, _declarations in _print_rules()
                     if 'chunkid' in selector]
        assert offenders == []
        assert 'chunkid' not in _print_block()

    def test_metadata_row_is_hidden_by_its_own_rule(self):
        assert 'display: none' in _print_declarations('tr.inforow')
        assert 'tr.inforow' in _print_block()


# ===========================================================================
# 2.1 The generated comparison file (fixture for the renderer tests)
# ===========================================================================

SOURCE_HEADING = 'BEGINNER TIP'
TRANSLATED_HEADING = 'BEGINNER TIP (TIPP FÜR ANFÄNGER)'
REDUCED_HEADING = 'TIPP FÜR ANFÄNGER'
TEXT_SOURCE = 'Ein Absatz mit Quelltext.'
TEXT_TRANSLATED = 'A paragraph with translated text.'
TRANSLATION_MODELNAME = 'deepseek-29'


def _make_store() -> Mainstore:
    """Source plus one translation, each with a text, a heading and an image chunk."""
    mainstore = Mainstore('book.epub')
    source_heading_chunk = Chunk('page.xhtml', 2, 'heading', SOURCE_HEADING)
    source_heading_chunk.headinglevel = 'h2'
    mainstore.source.chunks = [
        Chunk('page.xhtml', 1, 'text', TEXT_SOURCE),
        source_heading_chunk,
        Chunk('page.xhtml', 3, 'image', 'images/figure.png'),
    ]
    mainstore.source.set_finished()
    translated_heading_chunk = Chunk('page.xhtml', 2, 'heading', TRANSLATED_HEADING)
    translated_heading_chunk.headinglevel = 'h2'
    translation = Translation(TRANSLATION_MODELNAME)
    translation.chunks = [
        Chunk('page.xhtml', 1, 'text', TEXT_TRANSLATED),
        translated_heading_chunk,
        Chunk('page.xhtml', 3, 'image', 'images/figure.png'),
    ]
    translation.set_finished()
    mainstore.translations = [translation]
    return mainstore


@pytest.fixture
def comparison_file(monkeypatch, tmp_path) -> str:
    """Generate a comparison file into tmp_path and return its markup."""
    monkeypatch.setattr(config, 'PATH_OUT', tmp_path)
    monkeypatch.setattr(config.cfg, 'use_markdown', False)
    monkeypatch.setattr(store, 'getbase64image', lambda _filename, _image: ('png', 'QUJD'))
    mainstore = _make_store()
    publication = Publication(mainstore)
    publication.genHTML_SideBySide([mainstore.source] + mainstore.translations)
    return (tmp_path / publication.html_filename).read_text(encoding='utf-8')


def _rows(markup: str, css_class: str) -> list[str]:
    """The `<tr class="...">` elements of the generated markup."""
    return re.findall(rf'<tr class="{css_class}">.*?</tr>', markup, re.DOTALL)


def _text_row(markup: str) -> str:
    """The body row that carries the source text chunk."""
    return next(row for row in re.findall(r'<tr>.*?</tr>', markup, re.DOTALL)
                if TEXT_SOURCE in row)


class TestGeneratedComparisonFile:
    def test_fixture_writes_a_comparison_table(self, comparison_file):
        assert '<table id="translationstable"' in comparison_file

    def test_fixture_covers_text_heading_and_image_chunks(self, comparison_file):
        assert TEXT_SOURCE in comparison_file
        assert TEXT_TRANSLATED in comparison_file
        assert len(_rows(comparison_file, 'headingrow')) == 1
        assert len(_rows(comparison_file, 'imagerow')) == 1

    def test_fixture_has_one_body_cell_per_column(self, comparison_file):
        assert _text_row(comparison_file).count('<td class="translation">') == 2


# ===========================================================================
# 2.2 One print-only heading cell per column
# ===========================================================================

class TestPrintHeadingRow:
    def test_each_project_gets_its_own_print_heading_cell(self, comparison_file):
        rows = _rows(comparison_file, 'headingrow-print')
        assert len(rows) == 1
        assert rows[0].count('<td class="translation">') == 2
        assert rows[0].count('<h2>') == 2

    def test_translated_heading_is_present(self, comparison_file):
        assert REDUCED_HEADING in _rows(comparison_file, 'headingrow-print')[0]

    def test_original_column_keeps_the_original_heading(self, comparison_file):
        assert f'<td class="translation"><h2>{SOURCE_HEADING}</h2></td>' in \
            _rows(comparison_file, 'headingrow-print')[0]

    def test_merged_heading_row_still_serves_the_screen(self, comparison_file):
        """The merged row is built from the source column (as before) and is never reduced."""
        merged_row = _rows(comparison_file, 'headingrow')[0]
        assert f'<th colspan="2"><h2>{SOURCE_HEADING}</h2></th>' in merged_row


# ===========================================================================
# 2.3 Bilingual headings reduce to the translation, print row only
# ===========================================================================

class TestBilingualHeadingReduction:
    def test_bilingual_heading_is_reduced_to_the_translation(self, comparison_file):
        assert f'<td class="translation"><h2>{REDUCED_HEADING}</h2></td>' in \
            _rows(comparison_file, 'headingrow-print')[0]

    def test_merged_screen_row_keeps_its_full_heading_text(self, comparison_file):
        """The reduction is display-only for the print row and never touches the screen row.

        The merged row is emitted from the source column; the reduced translation of the
        print row must not appear there.
        """
        merged_row = _rows(comparison_file, 'headingrow')[0]
        assert SOURCE_HEADING in merged_row
        assert REDUCED_HEADING not in merged_row

    def test_unrelated_parenthetical_is_kept(self):
        publication = Publication(Mainstore('book.epub'))
        assert publication._heading_for_print('Hinweis (siehe Anhang)', 'EINLEITUNG') == \
            'Hinweis (siehe Anhang)'

    def test_heading_without_bilingual_parenthetical_is_kept(self):
        publication = Publication(Mainstore('book.epub'))
        assert publication._heading_for_print('BEGINNER TIP: Einführung', 'BEGINNER TIP') == \
            'BEGINNER TIP: Einführung'

    def test_plain_heading_is_unchanged(self):
        publication = Publication(Mainstore('book.epub'))
        assert publication._heading_for_print('EINLEITUNG', 'EINLEITUNG') == 'EINLEITUNG'

    def test_source_heading_with_parentheses_still_reduces(self):
        publication = Publication(Mainstore('book.epub'))
        assert publication._heading_for_print('Tipps (Teil 1) (Tipps (Teil 1))', 'Tipps (Teil 1)') == \
            'Tipps (Teil 1)'


# ===========================================================================
# 2.4 Print-only column labels
# ===========================================================================

class TestPrintColumnLabels:
    def test_print_head_holds_one_label_per_project(self, comparison_file):
        head = re.search(r'<thead class="printhead">.*?</thead>', comparison_file, re.DOTALL).group(0)
        assert head.count('<td class="translation">') == 2
        assert 'Original (1)' in head
        assert f'{TRANSLATION_MODELNAME} (2)' in head

    def test_labels_are_toggleable_cells_not_header_cells(self, comparison_file):
        """A `th` cell would not be hidden by the existing column toggle."""
        head = re.search(r'<thead class="printhead">.*?</thead>', comparison_file, re.DOTALL).group(0)
        assert not re.search(r'<th[\s>]', head)
        assert head.count('class="translation"') == 2

    def test_print_head_precedes_the_table_body(self, comparison_file):
        assert comparison_file.index('<thead class="printhead">') < comparison_file.index('<tbody>')


# ===========================================================================
# 2.5 The metadata row is a well-formed table row
# ===========================================================================

class TestMetadataRow:
    def test_metadata_row_is_a_complete_table_row(self, comparison_file):
        rows = _rows(comparison_file, 'inforow')
        assert len(rows) == 1
        assert rows[0].count('<td class="translation">') == 2

    def test_metadata_text_is_present_on_screen(self, comparison_file):
        row = _rows(comparison_file, 'inforow')[0]
        assert 'Modellname' in row
        assert 'wordcount' in row

    def test_every_row_of_the_table_is_closed(self, comparison_file):
        table = comparison_file[comparison_file.index('<table'):comparison_file.index('</table>')]
        assert table.count('<tr') == table.count('</tr>')


# ===========================================================================
# 2.6 The on-screen output is otherwise unchanged
# ===========================================================================

class TestScreenOutputUnchanged:
    def test_navigation_bar_with_both_checkbox_groups(self, comparison_file):
        assert '<nav class="navbar"><div class="controls">' in comparison_file
        assert 'id="toggleCol1" checked' in comparison_file
        assert 'id="toggleCol2" checked' in comparison_file
        assert 'id="textcompare"' in comparison_file
        assert f'>{TRANSLATION_MODELNAME} (2)</label>' in comparison_file

    def test_body_cells_and_chunk_id_markers_are_emitted(self, comparison_file):
        text_row = _text_row(comparison_file)
        assert text_row.count('<td class="translation">') == 2
        assert '<cs class="chunkid">1</cs>' in text_row

    def test_heading_and_image_rows_are_emitted(self, comparison_file):
        assert '<th colspan="2">' in _rows(comparison_file, 'headingrow')[0]
        assert 'data:image/png;base64,QUJD' in _rows(comparison_file, 'imagerow')[0]

    def test_script_and_print_style_travel_with_the_file(self, comparison_file):
        assert '<script>' in comparison_file
        assert '@media print' in comparison_file
