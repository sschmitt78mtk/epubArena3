"""Format guard for translated table chunks.

Shared by the processing run (process.py) and the offline repair tool
(repair_tables.py). A language model that answers a table request with a
Markdown pipe table instead of HTML must not be able to push broken table
markup into a published book, so a stored 'table' chunk is checked here and,
where possible, repaired before it enters the store.
"""

from __future__ import annotations # pylint: disable=unused-variable

import re

import markdown
from bs4 import BeautifulSoup

# Added to a copy of the promptset when an answer for a table chunk contains no
# table markup at all; the request is then repeated exactly once with it.
STRICT_TABLE_INSTRUCTION = (
    '\nAntworte ausschließlich mit der vollständigen HTML-Tabelle '
    '(<table>...</table>) und ohne Markdown-Tabellensyntax (keine |-Zeilen).\n'
)

_FENCE_BLOCK = re.compile(r'```[^\n]*\n?(.*?)```', re.DOTALL)
_FENCE_OPEN = re.compile(r'```[^\n]*\n?')
_TABLE_TAG = re.compile(r'<table[\s>]', re.IGNORECASE)
_ROW_TAG = re.compile(r'<tr[\s>]', re.IGNORECASE)
_TABLE_CLOSE = re.compile(r'</table\s*>', re.IGNORECASE)
_DANGLING_TAG = re.compile(r'<[^<>]*$')  # a tag cut off at the end, e.g. '<td style="'
_MD_ROW = re.compile(r'^\s*\|.*\|\s*$')  # a Markdown table row, e.g. '| a | b |'
# a Markdown separator row, e.g. '|---|---|' or '--- | :---: | ---' (needs a '|')
_MD_SEPARATOR = re.compile(r'^\s*\|?\s*:?-{1,}:?\s*(?:\|\s*:?-{1,}:?\s*)*\|?\s*$')
_PARA = re.compile(r'^<p>(.*)</p>$', re.DOTALL)
_MD_CELL_SEP = re.compile(r'(?<!\\)\|')  # a '|' that is not escaped as '\|'


def strip_code_fences(answer: str | None) -> str:
    """Return an answer without wrapping code fences and surrounding prose.

    A fenced block (with or without a language tag) is unwrapped and everything
    around it is dropped, so ``'Here:\\n```html\\n<table>..</table>\\n```\\ntail'``
    yields ``'<table>..</table>'``. An answer without a closed fence keeps its
    content; only a leading fence marker is removed.
    """
    if not answer:
        return answer or ''
    blocks = _FENCE_BLOCK.findall(answer)
    if blocks:
        return max(blocks, key=len).strip()
    return _FENCE_OPEN.sub('', answer, count=1).strip()


def contains_table_markup(text: str | None) -> bool:
    """True when the text contains an HTML table element."""
    return bool(text) and bool(_TABLE_TAG.search(text))


def is_truncated_table(text: str | None) -> bool:
    """True when an HTML table in the text was cut off before it was closed.

    A model that runs into its output-token limit stops mid-table, e.g. with
    ``'...</tr>\n<tr><td style="'``. Such an answer contains table markup, so it
    passes the plain markup check, but every ``<table>`` it opens is not closed
    again or it ends inside a tag. Inserted into a page as-is it swallows all
    following content into the open table.
    """
    if not contains_table_markup(text):
        return False
    if len(_TABLE_TAG.findall(text)) > len(_TABLE_CLOSE.findall(text)):
        return True
    return bool(_DANGLING_TAG.search(text.rstrip()))


def close_open_tags(text: str | None) -> str:
    """Return table HTML that cannot leak into the surrounding page.

    Content that is not a truncated table is returned unchanged (byte-identical).
    A truncated table loses its dangling partial tag and gets every open element
    closed, so the rows that were translated stay visible and the page layout
    after it is intact.
    """
    if not text or not is_truncated_table(text):
        return text or ''
    trimmed = _DANGLING_TAG.sub('', text.rstrip())
    return str(BeautifulSoup(trimmed, 'html.parser'))


def count_html_rows(text: str | None) -> int:
    """Number of ``<tr>`` rows in an HTML table (0 when there is none)."""
    return len(_ROW_TAG.findall(text or ''))


def _find_separator_index(lines: list[str]) -> int | None:
    """Index of a Markdown table separator row that directly follows a header row."""
    for index, line in enumerate(lines):
        if index == 0 or '|' not in line:
            continue
        if _MD_SEPARATOR.match(line) and _MD_ROW.match(lines[index - 1]):
            return index
    return None


def is_markdown_table(text: str | None) -> bool:
    """True when the text contains a Markdown pipe table (header and separator row)."""
    if not text:
        return False
    return _find_separator_index(text.splitlines()) is not None


def _split_md_row(line: str) -> list[str]:
    """Split a Markdown table row into its cells (escaped pipes stay in the cell)."""
    text = line.strip()
    if text.startswith('|'):
        text = text[1:]
    if text.endswith('|') and not text.endswith('\\|'):
        text = text[:-1]
    return _MD_CELL_SEP.split(text)


def _unwrap_single_paragraph(html: str) -> str:
    """Drop a single enclosing ``<p>`` when the paragraph body holds the table."""
    match = _PARA.match(html)
    if match and contains_table_markup(match.group(1)):
        return match.group(1).strip()
    return html


def markdown_table_to_html(answer: str | None) -> str | None:
    """Convert a Markdown pipe table in an answer to an HTML table.

    The answer is trimmed to the pipe block, the separator row is aligned to the
    header (models sometimes emit extra dashes, which the Markdown parser
    rejects) and a blank line is put in front of the block so the parser starts
    a new block. Returns ``None`` when the answer yields no table element - the
    caller then keeps the source content instead of guessing.
    """
    if not answer:
        return None
    lines = answer.splitlines()
    separator_index = _find_separator_index(lines)
    if separator_index is None:
        return None
    header = lines[separator_index - 1]
    body: list[str] = []
    for line in lines[separator_index + 1:]:
        if _MD_ROW.match(line):
            body.append(line)
        else:
            break
    column_count = len(_split_md_row(header))
    if column_count == 0:
        return None
    separator = '|' + '|'.join(['---'] * column_count) + '|'
    block = '\n'.join([header, separator] + body)
    html = markdown.markdown('\n\n' + block, extensions=['tables']).strip()
    html = _unwrap_single_paragraph(html)
    return html if contains_table_markup(html) else None
