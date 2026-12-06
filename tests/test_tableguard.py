"""
Unit tests for tableguard.py - the format guard for translated table chunks.

The guard keeps a stored 'table' chunk in HTML form: it accepts an HTML table,
unwraps code fences/prose, retries once with a strict instruction, converts a
Markdown pipe table to HTML and otherwise falls back to the source content.
It is used by the processing run (process.py) and by the offline repair tool
(repair_tables.py).
Run with:  python -m pytest tests/test_tableguard.py -v
"""

import sys
from pathlib import Path

# Ensure project root is on sys.path so imports work from the tests/ directory
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tableguard import (
    STRICT_TABLE_INSTRUCTION,
    close_open_tags,
    contains_table_markup,
    count_html_rows,
    is_markdown_table,
    is_truncated_table,
    markdown_table_to_html,
    strip_code_fences,
)

import asyncio

import config  # imported first: bootstraps the config <-> prompts import cycle
import errorLog
from prompts import Promptset
from process import Processor
import store
from store import Chunk, Mainstore, Publication, Translation


# ===========================================================================
# 1.1 Stripping code fences and surrounding prose
# ===========================================================================

class TestStripCodeFences:
    def test_fenced_answer_is_unwrapped(self):
        answer = '```html\n<table><tr><td>a</td></tr></table>\n```'
        assert strip_code_fences(answer) == '<table><tr><td>a</td></tr></table>'

    def test_bare_fence_is_unwrapped(self):
        """A fence without a language tag is unwrapped just the same."""
        answer = '```\n<table><tr><td>a</td></tr></table>\n```'
        assert strip_code_fences(answer) == '<table><tr><td>a</td></tr></table>'

    def test_unfenced_answer_is_unchanged(self):
        answer = '<table><tr><td>a</td></tr></table>'
        assert strip_code_fences(answer) == answer

    def test_surrounding_prose_is_removed(self):
        answer = 'Hier die Tabelle:\n\n```html\n<table><tr><td>a</td></tr></table>\n```\nFertig.'
        assert strip_code_fences(answer) == '<table><tr><td>a</td></tr></table>'

    def test_unclosed_fence_marker_is_removed(self):
        answer = '```html\n<table><tr><td>a</td></tr></table>'
        assert strip_code_fences(answer) == '<table><tr><td>a</td></tr></table>'

    def test_empty_answer_stays_empty(self):
        assert strip_code_fences('') == ''


# ===========================================================================
# 1.2 Markdown-table detection and HTML row counting
# ===========================================================================

class TestTableDetection:
    def test_markdown_pipe_table_detected(self):
        answer = '| FELD | SPEZIFIKATION |\n|---|---|\n| Produkt | Cape |'
        assert is_markdown_table(answer)

    def test_html_table_is_not_a_markdown_table(self):
        answer = '<table><tr><td>a</td><td>b</td></tr></table>'
        assert contains_table_markup(answer)
        assert not is_markdown_table(answer)

    def test_plain_prose_is_not_a_markdown_table(self):
        assert not is_markdown_table('Nur ein Satz mit einem | Zeichen.')

    def test_empty_answer_has_no_table(self):
        assert not contains_table_markup('')
        assert not is_markdown_table('')
        assert count_html_rows('') == 0

    def test_none_is_handled_like_empty(self):
        assert not contains_table_markup(None)
        assert not is_markdown_table(None)
        assert count_html_rows(None) == 0


class TestCountHtmlRows:
    def test_html_table_rows_counted(self):
        answer = '<table><tr><td>a</td></tr><tr><td>b</td></tr><tr><td>c</td></tr></table>'
        assert count_html_rows(answer) == 3

    def test_table_with_merged_cells_rows_counted(self):
        answer = ('<table><tr><td rowspan="2">a</td><td>b</td></tr>'
                  '<tr><td colspan="2">c</td></tr></table>')
        assert count_html_rows(answer) == 2

    def test_content_without_rows_counts_zero(self):
        assert count_html_rows('<p>kein table</p>') == 0


# ===========================================================================
# 1.3 Markdown-to-HTML table conversion
# ===========================================================================

class TestMarkdownTableToHtml:
    def test_table_following_prose_text(self):
        answer = 'Hier die Tabelle:\n\n| a | b |\n|---|---|\n| 1 | 2 |'
        html = markdown_table_to_html(answer)
        assert contains_table_markup(html)
        assert 'Hier die Tabelle' not in html
        assert count_html_rows(html) == 2

    def test_fenced_table(self):
        answer = '```\n| a | b |\n|---|---|\n| 1 | 2 |\n```'
        html = markdown_table_to_html(answer)
        assert contains_table_markup(html)
        assert count_html_rows(html) == 2

    def test_three_column_table(self):
        answer = '| A | B | C |\n|---|---|---|\n| 1 | 2 | 3 |'
        html = markdown_table_to_html(answer)
        assert html.count('<th>') == 3
        assert html.count('<td>') == 3

    def test_pipe_characters_inside_cells(self):
        answer = '| a | b |\n|---|---|\n| x \\| y | z |'
        html = markdown_table_to_html(answer)
        assert '<td>x | y</td>' in html
        assert '<td>z</td>' in html

    def test_answer_that_is_not_a_table(self):
        assert markdown_table_to_html('Nur ein Satz ohne Tabelle.') is None
        assert markdown_table_to_html('') is None
        assert markdown_table_to_html(None) is None

    def test_separator_with_extra_dashes_is_aligned_to_header(self):
        """Shape seen in a real store: the separator has one dash column too many."""
        answer = '| A | B | C |\n|---|---|---|---|\n| 1 | 2 | 3 |\n| 4 | 5 | 6 |'
        html = markdown_table_to_html(answer)
        assert contains_table_markup(html)
        assert count_html_rows(html) == 3

    def test_cell_text_row_and_column_order_preserved(self):
        answer = '| H1 | H2 |\n|---|---|\n| a1 | a2 |\n| b1 | b2 |'
        html = markdown_table_to_html(answer)
        positions = [html.index(token) for token in ('H1', 'H2', 'a1', 'a2', 'b1', 'b2')]
        assert positions == sorted(positions)


# ===========================================================================
# 2.1 The shared finalize ladder of the processing run
# ===========================================================================

SOURCE_TABLE = ('<table><tr><td>FELD</td><td>WERT</td></tr>'
                '<tr><td>Produkt</td><td>Cape</td></tr></table>')
MARKDOWN_TABLE = '| FELD | WERT |\n|---|---|\n| Produkt | Umhang |'
HTML_RETRY_TABLE = ('<table><tr><td>FELD</td><td>WERT</td></tr>'
                    '<tr><td>Produkt</td><td>Federbedeckung</td></tr></table>')


class StubLlm:
    """Minimal stand-in for call.Llmcaller: queues answers and records calls."""

    def __init__(self, *answers, simulate=False):
        self.answers = list(answers)
        self.simulate = simulate
        self.calls = []

    async def request_async(self, instruct_text, activepromptset, max_token_override=0):
        self.calls.append({
            'text': instruct_text,
            'postPrompt': activepromptset.postPrompt,
            'max_tokens': max_token_override,
        })
        if not self.answers:
            return None
        if len(self.answers) == 1:
            return self.answers[0]
        return self.answers.pop(0)


def _make_processor(prompt=None):
    prompt = prompt or Promptset(1, 'sys', 'pre', 'post', 'info')
    mainstore = Mainstore('dummy.epub')
    return Processor(Translation('Original'), Translation('t-1'), mainstore, 't-1', prompt)


def _capture_logs(monkeypatch):
    """Record errorLog.log.error/.warning calls and return the two lists."""
    errors, warnings = [], []
    monkeypatch.setattr(errorLog.log, 'error', errors.append)
    monkeypatch.setattr(errorLog.log, 'warning', warnings.append)
    return errors, warnings


class TestFinalizeAnswerLadder:
    def test_html_answer_is_accepted_without_retry(self):
        processor = _make_processor()
        llm = StubLlm()
        chunk = Chunk('page.xhtml', 7, 'table', SOURCE_TABLE)
        result = asyncio.run(processor._finalize_answer(llm, chunk, HTML_RETRY_TABLE, 1500))
        assert result == HTML_RETRY_TABLE
        assert llm.calls == []

    def test_retry_path_stores_the_retried_html(self):
        prompt = Promptset(1, 'sys', 'pre', 'post', 'info')
        processor = _make_processor(prompt)
        llm = StubLlm(HTML_RETRY_TABLE)
        chunk = Chunk('page.xhtml', 7, 'table', SOURCE_TABLE)
        result = asyncio.run(processor._finalize_answer(llm, chunk, MARKDOWN_TABLE, 1500))
        assert result == HTML_RETRY_TABLE
        assert len(llm.calls) == 1
        assert llm.calls[0]['max_tokens'] == 1500
        assert STRICT_TABLE_INSTRUCTION.strip() in llm.calls[0]['postPrompt']
        assert prompt.postPrompt == 'post'  # the run's promptset stays untouched

    def test_conversion_path_when_the_retry_is_markdown_too(self):
        processor = _make_processor()
        llm = StubLlm(MARKDOWN_TABLE)
        chunk = Chunk('page.xhtml', 7, 'table', SOURCE_TABLE)
        result = asyncio.run(processor._finalize_answer(llm, chunk, MARKDOWN_TABLE, 1500))
        assert contains_table_markup(result)
        assert 'Umhang' in result  # converted from the model answer ...
        assert 'Cape' not in result  # ... not from the source table

    def test_fallback_path_keeps_the_source_and_records_an_error(self, monkeypatch):
        processor = _make_processor()
        llm = StubLlm('immer noch keine Tabelle')
        chunk = Chunk('page.xhtml', 7, 'table', SOURCE_TABLE)
        errors, _ = _capture_logs(monkeypatch)
        result = asyncio.run(processor._finalize_answer(llm, chunk, 'keine Tabelle', 1500))
        assert result == SOURCE_TABLE
        assert any('chunk 7' in message for message in errors)

    def test_simulation_mode_is_skipped(self):
        processor = _make_processor()
        llm = StubLlm(simulate=True)
        chunk = Chunk('page.xhtml', 7, 'table', SOURCE_TABLE)
        result = asyncio.run(processor._finalize_answer(llm, chunk, 'SIMOK', 1500))
        assert result == 'SIMOK'
        assert llm.calls == []

    def test_non_table_chunk_is_untouched(self):
        processor = _make_processor()
        llm = StubLlm()
        chunk = Chunk('page.xhtml', 8, 'text', 'Ein Absatz.')
        result = asyncio.run(processor._finalize_answer(llm, chunk, MARKDOWN_TABLE, 1500))
        assert result == MARKDOWN_TABLE
        assert llm.calls == []

    def test_source_without_html_table_is_not_judged(self):
        processor = _make_processor()
        llm = StubLlm()
        chunk = Chunk('page.xhtml', 9, 'table', '| a |\n|---|\n| 1 |')  # legacy Markdown source
        result = asyncio.run(processor._finalize_answer(llm, chunk, MARKDOWN_TABLE, 1500))
        assert result == MARKDOWN_TABLE
        assert llm.calls == []


# ===========================================================================
# 2.3 Row-loss reporting after the ladder
# ===========================================================================

SOURCE_TABLE_4_ROWS = ('<table><tr><td>a</td></tr><tr><td>b</td></tr>'
                       '<tr><td>c</td></tr><tr><td>d</td></tr></table>')
MARKDOWN_TABLE_2_ROWS = '| a |\n|---|\n| b |'
HTML_TABLE_2_ROWS = '<table><tr><td>a</td></tr><tr><td>b</td></tr></table>'


class TestRowLossReporting:
    def test_shortened_markdown_answer_records_error_and_keeps_content(self, monkeypatch):
        processor = _make_processor()
        llm = StubLlm(MARKDOWN_TABLE_2_ROWS)
        chunk = Chunk('page.xhtml', 7, 'table', SOURCE_TABLE_4_ROWS)
        errors, _ = _capture_logs(monkeypatch)
        result = asyncio.run(processor._finalize_answer(llm, chunk, MARKDOWN_TABLE_2_ROWS, 1500))
        assert contains_table_markup(result)  # the converted table is kept ...
        assert result != SOURCE_TABLE_4_ROWS  # ... not replaced by the source
        assert count_html_rows(result) == 2
        assert any('chunk 7' in message for message in errors)

    def test_shortened_html_answer_records_error_without_retry(self, monkeypatch):
        processor = _make_processor()
        llm = StubLlm()
        chunk = Chunk('page.xhtml', 7, 'table', SOURCE_TABLE_4_ROWS)
        errors, _ = _capture_logs(monkeypatch)
        result = asyncio.run(processor._finalize_answer(llm, chunk, HTML_TABLE_2_ROWS, 1500))
        assert result == HTML_TABLE_2_ROWS
        assert llm.calls == []
        assert any('chunk 7' in message for message in errors)

    def test_complete_table_records_no_error(self, monkeypatch):
        processor = _make_processor()
        llm = StubLlm(MARKDOWN_TABLE)
        chunk = Chunk('page.xhtml', 7, 'table', SOURCE_TABLE)
        errors, _ = _capture_logs(monkeypatch)
        result = asyncio.run(processor._finalize_answer(llm, chunk, MARKDOWN_TABLE, 1500))
        assert count_html_rows(result) == count_html_rows(SOURCE_TABLE)
        assert errors == []



# ===========================================================================
# Truncated table answers (model stopped at its output-token limit)
# ===========================================================================

# the real failure in xmlbasics.epub chunk 6: cut off inside a tag
TRUNCATED_TABLE = ('<table class="tab-no-border">\n<tr>\n<td style="vertical-align:top;">Vorwort</td>\n'
                   '</tr>\n<tr><td style="')
TRUNCATED_BETWEEN_ROWS = '<table><tr><td>a</td></tr><tr><td>b'


class TestTruncatedTableDetection:
    def test_cut_inside_a_tag_is_truncated(self):
        assert is_truncated_table(TRUNCATED_TABLE)

    def test_unclosed_table_is_truncated(self):
        assert is_truncated_table(TRUNCATED_BETWEEN_ROWS)

    def test_complete_table_is_not_truncated(self):
        assert not is_truncated_table(SOURCE_TABLE)

    def test_nested_table_with_missing_outer_close_is_truncated(self):
        assert is_truncated_table('<table><tr><td><table><tr><td>x</td></tr></table></td></tr>')

    def test_text_without_table_is_not_truncated(self):
        assert not is_truncated_table('ein Absatz <b')
        assert not is_truncated_table(None)


class TestCloseOpenTags:
    def test_complete_table_is_returned_unchanged(self):
        table = '<table><tr><td>a&nbsp;b</td></tr></table>'
        assert close_open_tags(table) == table

    def test_dangling_tag_is_dropped_and_table_closed(self):
        repaired = close_open_tags(TRUNCATED_TABLE)
        assert not is_truncated_table(repaired)
        assert 'Vorwort' in repaired
        assert 'style="' not in repaired.split('Vorwort')[1]  # the partial tag is gone

    def test_open_cells_and_rows_are_closed(self):
        repaired = close_open_tags(TRUNCATED_BETWEEN_ROWS)
        assert repaired.endswith('</td></tr></table>')
        assert count_html_rows(repaired) == 2

    def test_empty_content(self):
        assert close_open_tags(None) == ''
        assert close_open_tags('') == ''


class TestFinalizeTruncatedAnswer:
    def test_truncated_answer_is_retried_and_complete_retry_stored(self, monkeypatch):
        prompt = Promptset(1, 'sys', 'pre', 'post', 'info')
        processor = _make_processor(prompt)
        llm = StubLlm(HTML_RETRY_TABLE)
        chunk = Chunk('page.xhtml', 6, 'table', SOURCE_TABLE)
        errors, _ = _capture_logs(monkeypatch)
        result = asyncio.run(processor._finalize_answer(llm, chunk, TRUNCATED_TABLE, 1500))
        assert result == HTML_RETRY_TABLE
        assert len(llm.calls) == 1
        assert llm.calls[0]['max_tokens'] == 1500
        assert any('chunk 6' in message for message in errors)

    def test_truncated_retry_falls_back_to_source(self, monkeypatch):
        processor = _make_processor()
        llm = StubLlm(TRUNCATED_BETWEEN_ROWS)
        chunk = Chunk('page.xhtml', 6, 'table', SOURCE_TABLE)
        errors, _ = _capture_logs(monkeypatch)
        result = asyncio.run(processor._finalize_answer(llm, chunk, TRUNCATED_TABLE, 1500))
        assert result == SOURCE_TABLE
        assert len(llm.calls) == 1  # retried exactly once
        assert any('chunk 6' in message for message in errors)

    def test_retry_without_table_falls_back_to_source(self, monkeypatch):
        processor = _make_processor()
        llm = StubLlm('keine Tabelle')
        chunk = Chunk('page.xhtml', 6, 'table', SOURCE_TABLE)
        _capture_logs(monkeypatch)
        result = asyncio.run(processor._finalize_answer(llm, chunk, TRUNCATED_TABLE, 1500))
        assert result == SOURCE_TABLE


class TestTruncatedTableRendering:
    def test_epub_chunk_closes_a_truncated_table(self):
        chunk = Chunk('page.xhtml', 6, 'table', TRUNCATED_TABLE)
        assert not is_truncated_table(chunk.htmlp())

    def test_epub_chunk_keeps_a_complete_table_unchanged(self):
        chunk = Chunk('page.xhtml', 6, 'table', SOURCE_TABLE)
        assert chunk.htmlp() == SOURCE_TABLE

    def test_side_by_side_rows_after_a_truncated_table_stay_two_columns(self, monkeypatch, tmp_path):
        monkeypatch.setattr(config, 'PATH_OUT', tmp_path)
        monkeypatch.setattr(config.cfg, 'use_markdown', False)
        mainstore = Mainstore('book.epub')
        mainstore.source.chunks = [Chunk('p.xhtml', 6, 'table', SOURCE_TABLE),
                                   Chunk('p.xhtml', 7, 'text', 'PREFACE')]
        translation = Translation('t-1')
        translation.chunks = [Chunk('p.xhtml', 6, 'table', TRUNCATED_TABLE),
                              Chunk('p.xhtml', 7, 'text', 'VORWORT')]
        mainstore.translations = [translation]
        publication = Publication(mainstore)
        publication.genHTML_SideBySide([mainstore.source, translation])
        markup = (tmp_path / publication.html_filename).read_text(encoding='utf-8')
        assert markup.count('<table') == markup.count('</table>')
        assert '<tr><td class="translation">PREFACE' in markup
