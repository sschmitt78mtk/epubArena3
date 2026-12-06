# Design

## Context

See `proposal.md` for motivation and `specs/` for the behavior contract. The relevant
current state:

- `collect.py` `Chunker.chunkit` stamps three kinds of content with one label:
  `<table>`, `<pre>`, and `<p class="source-code">` all become `chunktype='table'`.
- `store.py` `Translation` holds `chunk_type_no_process = ['image','table']`; `process.py`
  copies those chunks through untouched in **two** places (`Processor` and
  `ProcessorMultiSource`).
- `store.py` already half-expects a `pre` type in `htmlp()` and `genMD()` but nothing
  ever emits it.
- `collect.py` `Extractor._chapter2title` collects the first two `<h1>` of a chapter with
  no table exclusion, and table chunks are published as raw HTML, so a heading inside a
  table can act as a structural/chapter heading.
- `Cleaner.clean()` (the markdownify path) is never called by the pipeline; `cleanchunks()`
  is a no-op. `use_markdown` only affects rendering.

Constraints: pickle state must stay loadable; don't rename serialized attributes; keep both
CLI and GUI run modes.

## Goals / Non-Goals

**Goals:**
- Make tables and code different chunk types so their handling can diverge.
- Gate table translation behind a persisted, UI-editable option.
- Neutralize headings inside tables everywhere they could act structurally.
- Show table translations in the side-by-side comparison.

**Non-Goals:**
- Migrating existing per-book pickles (see Decisions).
- Changing the LLM prompt text or the headings translation flow.
- Reworking EPUB/Markdown publication beyond the `pre`-type handling the new type requires.

## Decisions

### D1: Split the label in the chunker; apply the toggle in the translation run
The chunker is the only stage that sees the raw tag, so it decides *kind* (`table` vs
`pre`). "Send to the LLM or not" is a processing decision and stays in `process.py`, which
already builds the skip set. Keeping the label stable means the toggle can be flipped and
re-run without re-parsing the EPUB; baking the toggle into the label would require
`reload_epub` and would corrupt the label's meaning for rendering.
*Alternative rejected:* emit `text` for translatable tables — destroys table rendering.

### D2: `pre` is the code type for both `<pre>` and source-code
One new value, matching the branches `store.py` already has. `<p class="source-code">`
and `<pre>` share it; a further `code` value adds no behavior today.
*Alternative rejected:* a distinct `code` type — more names, no consumer difference.

### D3: Effective skip set computed per run, not stored
Keep `Translation.chunk_type_no_process = ['image','pre']` as the always-skip base and add
`table` at processing time when `translate_tables` is off. Factor this into one helper used
by both `Processor` and `ProcessorMultiSource` so the two call sites cannot drift.
*Alternative rejected:* mutate the persisted list on `Translation` — leaks config into stored
state and breaks for old stores.

### D4: Normalize headings inside tables at chunk time
When the chunker builds a table chunk, rewrite `<h1>`–`<h6>` in the table HTML to `<b>`.
Single choke point; the bold then flows through the source chunk, the LLM (when translated),
and every output. `_chapter2title` additionally ignores headings with a `<table>` ancestor,
because it re-parses the raw body (not the chunk).
*Alternative rejected:* rewriting at render time — touches `htmlp()`, `genHTML`, SBS, EPUB,
and leaves the source chunk with a misleading heading.

### D5: Side-by-side renders table/per column with a source fallback
Replace the merged source-only table row with per-column rendering: original in column 0,
each translation via the existing `_content_by_chunk_id`, falling back to the original when
a column has no content (which also covers the disabled-toggle case, since untranslated
tables are copied through). Add a `pre` branch so code is not escaped into `<p>`.
*Alternative rejected:* keep the merged row — hides translations from the comparison.

### D6: New `translate_tables` config flag, read defensively
Add `translate_tables = False` to `Configuration`; expose a checkbox in the form. Because
`config.cfg` is replaced by `pickle.load(laststate.pkl)`, read it as
`getattr(config.cfg, 'translate_tables', False)` at the processing site so an older state
file without the field does not raise.

### D7: Legacy pickles are not migrated
Old stores label code as `table`; distinguishing it is impossible after the fact. Correct
behavior requires a freshly chunked book. This is accepted and documented, not handled.

## Risks / Trade-offs

- **LLM may not preserve table structure or the injected `<b>`** → keep tables intact via the
  existing translation prompt and document the expectation; a malformed result degrades one
  chunk, not the run.
- **New `pre` type leaking into unhandled renderers (shown escaped)** → checklist every
  `chunktype` branch (`htmlp`, `genHTML`, SBS, `genMD`, `genEPUB`) and cover with tests.
- **Two processing methods drifting** → one shared helper for the skip set (D3).
- **`config.cfg` from an old pickle missing the field** → `getattr(..., False)` (D6).
- **Source chunk is no longer byte-verbatim inside tables** → intended; the bold form is the
  desired rendering (D4).

## Migration Plan

No data migration. Behavior changes take effect on the next chunk/process run; existing
books need `reload_epub` to adopt the new labels. Rollback is reverting the code; no stored
schema changes are introduced (the base type list keeps a superset meaning).

## Open Questions

- Exact prompt wording that best preserves table markup and `<b>` is best tuned during
  implementation and can change without touching the specs.
- Whether the side-by-side table columns need a small CSS addition (borders/padding) can be
  decided while implementing `genHTML_SideBySide`.
