# Tasks

## 1. Conversion and validation helpers

- [x] 1.1 Create `tests/test_tableguard.py` and the new module `tableguard.py` with the strict retry instruction and a helper that strips code fences and surrounding prose from an answer; verify with cases for a fenced answer, a bare fence and an unfenced answer (`python -m pytest tests/test_tableguard.py -v`).
- [x] 1.2 Add Markdown-table detection and HTML row counting to `tableguard.py`, with cases in `tests/test_tableguard.py` for a Markdown pipe table, an HTML table, a table with merged cells and an empty answer; verify with `python -m pytest tests/test_tableguard.py -v`.
- [x] 1.3 Add the Markdown-to-HTML table conversion to `tableguard.py` (trim to the pipe block, insert the blank line the parser needs, unwrap a single enclosing paragraph, return no result when no table comes out), with cases for a table following prose text, a fenced table, a three-column table, pipe characters inside cells and an answer that is not a table; verify with `python -m pytest tests/test_tableguard.py -v`.

## 2. Guard in the processing run

- [x] 2.1 Add one shared `Processor._finalize_answer(...)` to `process.py` implementing the ladder (accept table markup; strip fence/prose; retry once with the strict instruction on a copy of the promptset using the run's token budget; convert Markdown to HTML; otherwise keep the source content and record an error naming the chunk) and skipping simulation mode; verify with async cases in `tests/test_tableguard.py` against a stubbed model client covering the retry path, the conversion path and the fallback path.
- [x] 2.2 Call the shared step from both answer sites (`Processor._do_async_impl` and `ProcessorMultiSource._do_async_impl`) ahead of the `allowLongAnswer` word-count rule; verify neither site contains a duplicated ladder and that `python -m pytest tests/ -v` passes.
- [x] 2.3 Report row loss after the ladder: compare the stored table's row count with the source table's row count and record an error naming the chunk; verify with a case for a shortened Markdown answer (error recorded, content kept) and a case for a complete table (no error).

## 3. Offline repair of existing stores

- [x] 3.1 Add the root tool `repair_tables.py` (dry run by default, `--apply` to write, `*.pkl.bak` backup before writing, per-chunk report with `converted` / `row-loss` / `unconvertible`, re-translation hint, no model calls, reusing the `tableguard` helper); verify `python repair_tables.py --help`, then a dry run and an applied run against a copy of a store with damaged tables — every convertible chunk must contain an HTML table afterwards, a backup must exist and the source store file must stay byte-identical until `--apply`.
- [x] 3.2 Document the repair workflow in the tool's own usage text (dry run, apply, backup, re-publish after repair, re-translate the chunks reported with row loss); verify `python repair_tables.py --help` names dry run, apply, backup and the re-publish step.

## 4. Documentation

- [x] 4.1 Add a domain-context line to `openspec/project.md` stating that answers for table chunks are format-checked (one retry, Markdown-to-HTML conversion, source fallback, row loss reported) and that an offline repair tool exists for stores already holding Markdown tables; verify the text names both the guard and the tool.

## 5. Integration checks

- [x] 5.1 Run `python -m pytest tests/ -v` and confirm the full suite passes (existing tests plus `tests/test_tableguard.py`).
- [x] 5.2 Run `pylint` on the new and changed modules (`tableguard.py`, `repair_tables.py`, `process.py`) and compare the message set with the saved baseline (`/tmp/pylint_baseline.txt`): no new message codes are allowed.
- [ ] 5.3 End-to-end: re-process the affected chunks of a book whose stored tables are Markdown (with table translation enabled and a force-redo), confirm the log shows the retry/conversion path instead of a raw Markdown answer and that the stored content contains a table element again, then re-publish and confirm the table renders in the side-by-side comparison and inside the generated EPUB.
