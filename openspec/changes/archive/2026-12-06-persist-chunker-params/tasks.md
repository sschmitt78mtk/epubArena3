# Tasks

## 1. Store

- [x] 1.1 Add `chunker_maxp` and `chunker_maxwords` (default `None`) to `Mainstore.__init__` in `store.py`; verify a new `Mainstore` has both set to `None`.
- [x] 1.2 Add `apply_chunker_params(estore)` to `store.py`: if both values (read with `getattr(..., None)`) are present, write them into `config.cfg` and log them; otherwise change nothing. Verify with tests for a store with values, a store without values and a legacy object lacking the attributes.

## 2. Recording during chunking

- [x] 2.1 In `epubArena3.run()`, copy `config.cfg.chunker_maxp` / `chunker_maxwords` into `estore` where the `Chunker` is created (initial chunking and `reload_epub`); verify by chunking a sample EPUB and checking the saved store holds the configured values.

## 3. Restoring on load

- [x] 3.1 Call `store.apply_chunker_params(...)` after `store.loadstore(...)` in `upload_file` (EPUB branch), `select_file` and `load_lastConfig` in `gui3.py`; verify that selecting a book chunked with non-default settings shows those values in the GUI form.

## 4. Side-by-side comparison

- [x] 4.1 Append `chunker: maxp <X> | maxwords <Y>` (or `chunker: unknown`) to the original column's info cell in `Publication.genHTML_SideBySide`; verify with tests for a store with values and one without (extend `tests/test_publication_print.py` or add a new test file).

## 5. Integration checks

- [x] 5.1 Run `python -m pytest tests/ -v` and confirm the full suite passes.
- [x] 5.2 Run `pylint store.py epubArena3.py gui3.py` and confirm no new message codes compared to before the change.
- [x] 5.3 End-to-end: load a legacy store (no settings) and confirm the GUI values stay unchanged and the comparison shows "unknown"; re-read it and confirm the settings are recorded, restored on re-selection and shown in the comparison.
