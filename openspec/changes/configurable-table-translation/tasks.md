# Tasks

## 1. Chunker: split `table` from `pre`

- [x] 1.1 In `collect.py` `Chunker.chunkit`, emit `chunktype='pre'` for the `<pre>` group instead of `'table'`; verify by updating the pre test in `tests/test_chunkit.py` to expect `pre` and running it.
- [x] 1.2 In `collect.py` `Chunker.chunkit`, emit `chunktype='pre'` for `<p class="source-code">` paragraphs at both flush sites; verify by updating `TestChunkitSourceCode` to expect `pre` and running it.
- [x] 1.3 In `collect.py` `Chunker.chunkit`, rewrite `<h1>`–`<h6>` inside the matched `<table>` content to `<b>` before creating the chunk; verify with a new `tests/test_chunkit.py` case asserting the table chunk contains `<b>` and no remaining `<h` tag.

## 2. Chapter title extraction

- [x] 2.1 In `collect.py` `Extractor._chapter2title`, ignore `<h1>` elements that have a `<table>` ancestor and derive the title from the first two remaining headings; verify with a test that a table-only `<h1>` yields no title and a table-then-real-`<h1>` chapter uses the real one.

## 3. Configuration and web UI

- [x] 3.1 Add `self.translate_tables = False` to `config.py` `Configuration.__init__`; verify `python -c "import config; print(config.cfg.translate_tables)"` prints `False`.
- [x] 3.2 Add a `translate_tables` checkbox row to `templates/gui3.html` next to `use_markdown`; verify a `GET /` response contains the checkbox.
- [x] 3.3 Handle `translate_tables` in `gui3.py` `index_post` (Form field + `config.cfg.__dict__['translate_tables'] = translate_tables == "on"`); verify submitting the form with the box checked persists `True` after reload.

## 4. Translation run

- [x] 4.1 Add one shared helper that returns the effective skip set (`['image','pre']`, plus `'table'` unless `getattr(config.cfg, 'translate_tables', False)`); verify with a new `tests/test_translation_scope.py` covering both toggle states.
- [x] 4.2 Use the helper in `process.py` `Processor._do_async_impl` for the skip decision; verify the module imports and existing tests still pass.
- [x] 4.3 Use the same helper in `process.py` `ProcessorMultiSource._do_async_impl`; verify both call sites reference the helper (no duplicated condition).
- [x] 4.4 Update `store.py` `Translation.__init__` to `chunk_type_no_process = ['image','pre']` and remove the dead `chunk_type_no_translate` attribute; verify a store loads and the attribute value is as expected.

## 5. Publication

- [x] 5.1 Add a `pre` branch to `store.py` `Publication.genHTML` so code renders raw (not escaped into `<p>`); verify generated HTML contains the unescaped code content.
- [x] 5.2 Update `store.py` `Publication.genHTML_SideBySide` so `table` (and `pre`) chunks render per column using `_content_by_chunk_id` with a source fallback; verify a sample output shows the translated table in the translation column and the original when no translation exists.

## 6. Documentation

- [x] 6.1 Update the `openspec/project.md` Domain Context chunk-type line to include `pre` and the `translate_tables` option; verify the text names both.

## 7. Integration checks

- [x] 7.1 Run `python -m pytest tests/ -v` and confirm the full suite passes.
- [x] 7.2 Run `pylint` on the changed modules and confirm no new errors.
- [x] 7.3 Process one table-containing EPUB with `translate_tables` off and on and confirm code chunks are never translated and the side-by-side shows original vs translated tables accordingly.
