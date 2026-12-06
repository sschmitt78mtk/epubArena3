# Proposal

## Why

epubArena3 collapses real HTML tables and code together: `<table>`, `<pre>` blocks,
and `<p class="source-code">` paragraphs all receive the same `chunktype='table'`,
which the processor copies through untouched (`chunk_type_no_process = ['image','table']`).
As a result the natural-language text inside tables is never translated, and there is no
way to opt table text in without also sending code blocks to the LLM. Separately, a heading
inside a table cell is picked up as a structural heading — it can even become the chapter
title. Table-heavy books therefore stay partly untranslated and can get mis-titled.

## What Changes

- **Split the overloaded `table` type:** the chunker emits `pre` for `<pre>` blocks and
  source-code paragraphs, keeping `table` for real HTML tables.
- **Configurable table translation:** a new persisted `translate_tables` option
  (default off) decides whether `table` chunks are sent to the LLM. `<pre>` and
  source-code chunks are **always** left untranslated.
- **New web-UI checkbox** `translate_tables` in the configuration form.
- **Headings inside tables become bold:** `<h1>`–`<h6>` inside a table are rewritten to
  bold `<b>` and are excluded from chapter-title extraction, so they never act as
  structural or chapter headings.
- **Side-by-side output shows translated tables:** each column renders that translation's
  table content, falling back to the original when no translation exists (including when
  table translation is disabled).

## Capabilities

### New Capabilities
- `content-chunking`: classify source content into typed chunks (`text`, `heading`,
  `image`, `table`, `pre`) and normalize headings inside tables to bold text.
- `translation-scope`: determine which chunk types are sent to the LLM, including the
  configurable table translation and permanently untranslated code blocks.
- `side-by-side-comparison`: render the original-vs-translation comparison, including
  table chunks per column with a source fallback.

### Modified Capabilities
<!-- No existing capabilities change; the project has no specs yet. -->

## Impact

- **Code:** `collect.py` (`Chunker.chunkit`, `Extractor._chapter2title`), `store.py`
  (`Translation` type lists, `genHTML`, `genHTML_SideBySide`), `process.py`
  (`Processor` and `ProcessorMultiSource`), `config.py` (`Configuration`),
  `gui3.py` (config form handling), `templates/gui3.html`.
- **Tests:** `tests/test_chunkit.py` expectations change for `<pre>`/source-code; new
  tests for headings-inside-tables and for the table translation gate.
- **No** new dependencies, no public API changes, no database.
- **Not migrated:** existing per-book pickle stores are out of scope; correct behavior
  requires a freshly chunked book.
