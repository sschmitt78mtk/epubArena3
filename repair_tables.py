#!/usr/bin/env python3
"""Offline repair of stored Markdown table answers (no language model involved).

Stores that were translated before the table-format guard existed can hold
``table`` chunks whose content is a Markdown pipe table instead of HTML. This
tool finds them, converts them with the same helper the pipeline uses and
reports a per-chunk outcome. It only writes when ``--apply`` is given, keeps a
``*.pkl.bak`` backup of the previous store and never calls a language model.

Examples:
    python repair_tables.py data/pkl/haekel.epub.pkl            # dry run
    python repair_tables.py data/pkl/haekel.epub.pkl --apply    # write
"""

from __future__ import annotations

import argparse
import pickle
import shutil
import sys
from pathlib import Path

import store  # pylint: disable=unused-import  # needed so pickle can resolve the stored classes
from errorLog import log
from tableguard import contains_table_markup, count_html_rows, is_truncated_table, markdown_table_to_html

USAGE = """\
Repair workflow:
  1. Dry run (default):
         python repair_tables.py data/pkl/<book>.epub.pkl
     Every affected chunk is reported and the store file is left untouched.
  2. Apply the repair:
         python repair_tables.py data/pkl/<book>.epub.pkl --apply
     A backup of the previous store is always created first
     (<book>.epub.pkl.bak), then the repaired store is written.
  3. Re-publish:
     Run a publish-only pass so the side-by-side comparison and the EPUB are
     rebuilt from the repaired store.
  4. Re-translate:
     Chunks reported as 'row-loss', 'unconvertible' or 'truncated' cannot be fixed offline;
     re-translate exactly those chunks (force-redo with ce_start = ce_stop =
     <chunk id>).

The tool never calls a language model.
"""


def _source_rows_by_chunk_id(mainstore) -> dict[int, int]:
    """Row count of every source chunk, so a shortened table can be spotted."""
    return {chunk.chunk_id: count_html_rows(chunk.content) for chunk in mainstore.source.chunks}


def _repair_translation(translation, source_rows: dict[int, int], apply: bool):
    """Repair the Markdown table chunks of one translation in place.

    Returns the three report buckets: converted, row-loss (converted but shorter
    than the source table) and unconvertible (left unchanged, needs a re-run).
    """
    converted, row_loss, unconvertible = [], [], []
    for chunk in translation.chunks:
        if chunk.chunktype != 'table' or contains_table_markup(chunk.content):
            continue
        html = markdown_table_to_html(chunk.content)
        if not html:
            unconvertible.append(chunk)
            continue
        rows = count_html_rows(html)
        expected_rows = source_rows.get(chunk.chunk_id, 0)
        if apply:
            chunk.content = html
        if expected_rows and rows < expected_rows:
            row_loss.append(chunk)
        else:
            converted.append(chunk)
    return converted, row_loss, unconvertible


def _truncated_chunks(translation) -> list:
    """Table chunks whose stored HTML table was cut off before it was closed.

    They are only reported: publishing closes the open tags so the page stays
    intact, but the missing rows need a re-translation.
    """
    return [chunk for chunk in translation.chunks
            if chunk.chunktype == 'table' and is_truncated_table(chunk.content)]


def repair_store(store_path: Path, apply: bool = False) -> int:
    """Run the repair and return a process exit code."""
    if not store_path.is_file():
        log.error(f'store nicht gefunden: {store_path}')
        return 1
    with open(store_path, 'rb') as file:
        mainstore = pickle.load(file)

    source_rows = _source_rows_by_chunk_id(mainstore)
    converted, row_loss, unconvertible, truncated = [], [], [], []
    for translation in mainstore.translations:
        truncated += [(translation.modelname, chunk) for chunk in _truncated_chunks(translation)]
        translation_converted, translation_row_loss, translation_unconvertible = _repair_translation(
            translation, source_rows, apply)
        converted += [(translation.modelname, chunk) for chunk in translation_converted]
        row_loss += [(translation.modelname, chunk) for chunk in translation_row_loss]
        unconvertible += [(translation.modelname, chunk) for chunk in translation_unconvertible]

    for modelname, chunk in converted:
        log.print(f'[converted]     {modelname} chunk {chunk.chunk_id} ({chunk.source_chaptername})')
    for modelname, chunk in row_loss:
        log.print(f'[row-loss]      {modelname} chunk {chunk.chunk_id} ({chunk.source_chaptername}) '
                  f'- konvertiert, aber weniger Zeilen als die Quelle')
    for modelname, chunk in unconvertible:
        log.print(f'[unconvertible] {modelname} chunk {chunk.chunk_id} ({chunk.source_chaptername}) '
                  f'- bitte erneut uebersetzen')

    for modelname, chunk in truncated:
        log.print(f'[truncated]     {modelname} chunk {chunk.chunk_id} ({chunk.source_chaptername}) '
                  f'- Tabelle abgeschnitten, bitte erneut uebersetzen')

    log.print(f'gefunden: {len(converted)} konvertiert, {len(row_loss)} mit Zeilenverlust, '
              f'{len(unconvertible)} nicht konvertierbar, {len(truncated)} abgeschnitten')
    if converted or row_loss:
        if apply:
            backup_path = store_path.with_name(store_path.name + '.bak')
            shutil.copy2(store_path, backup_path)
            with open(store_path, 'wb') as file:
                pickle.dump(mainstore, file)
            log.print(f'backup: {backup_path}')
            log.print(f'store geschrieben: {store_path}')
            log.print('Naechster Schritt: publish-only laufen lassen, um Side-by-Side und EPUB neu zu erzeugen.')
        else:
            log.print('dry run - nichts geschrieben. Mit --apply die Store-Datei reparieren')
            log.print('(vorher wird automatisch eine *.pkl.bak-Sicherung angelegt).')
    if row_loss or unconvertible or truncated:
        ids = sorted({chunk.chunk_id for _, chunk in row_loss + unconvertible + truncated})
        ids = [str(chunk_id) for chunk_id in ids]
        log.print(f'erneut uebersetzen (force-redo, ce_start = ce_stop = je Chunk): {", ".join(ids)}')
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog='repair_tables.py',
        description='Repair stored Markdown table answers in an epubArena3 store (never calls a language model).',
        epilog=USAGE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument('store', help='path to the Mainstore pickle, e.g. data/pkl/<book>.epub.pkl')
    parser.add_argument('--apply', action='store_true',
                        help='write the repaired store (a *.pkl.bak backup is created first); '
                             'without this flag the tool is a dry run that changes nothing')
    args = parser.parse_args(argv)
    return repair_store(Path(args.store), apply=args.apply)


if __name__ == '__main__':
    sys.exit(main())

