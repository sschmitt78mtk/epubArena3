# Proposal

## Why

The pipeline stores whatever a language model returns for a `table` chunk without checking
its shape. When a model answers with a Markdown pipe table instead of HTML, the table markup
is lost: the side-by-side comparison shows raw `| Zelle |` text and the generated EPUB
contains no `<table>` element at all. This was observed on a real book (`haekel.epub`): 10 of
41 tables were stored as Markdown, and the produced EPUB carried the affected table as plain
text. Because the damaged answer is stored like any other answer, the defect survives into
every later publication of that book.

## What Changes

- **Table answers are format-checked before they are stored.** If the source of a `table`
  chunk is an HTML table and the answer contains no table markup, the system escalates:
  (1) retry the request **once** with an explicit "answer in HTML only" instruction,
  (2) convert a Markdown pipe table in the answer (retried or original) to an HTML table,
  (3) as a last resort keep the original source content for that chunk.
- **Failures are visible.** Every escalation step and every unrepairable answer is recorded as
  a chunk-level error naming the chunk id.
- **Row loss is reported.** The stored table is compared with the source row count afterwards;
  a table with missing rows is reported with its chunk id so it can be re-translated.
- **New offline maintenance tool** to repair stores that already contain Markdown table
  answers: dry run by default, writes only when explicitly applied, backs the store up first,
  and never calls a language model.
- **Renderers stay unchanged.** The side-by-side comparison and the EPUB/Markdown publishers
  keep rendering stored content as-is; correctness is enforced where an answer enters the
  store, so no output path can be forgotten.
- **Not changed:** prompt data (`data/cfg/prompts.json`) and the chunker. Promptset 29 embeds a
  Markdown pipe table in its system message and is the only prompt that produced damaged
  tables (10 of 41 tables in `haekel.epub`, 0 damaged tables in books translated with other
  promptsets, including runs with 603 and 486 tables). That is recorded as the likely root
  cause, but the guard is designed to hold regardless of prompt wording.

## Capabilities

### New Capabilities
- `table-translation-format`: define how an answer for a table chunk is verified and repaired
  before it is stored (HTML shape, one retry, Markdown-to-HTML conversion, source fallback,
  row-loss reporting), that other chunk types are unaffected, and that stores already holding
  Markdown table answers can be repaired offline.

### Modified Capabilities
<!-- No existing capability changes: "translation-scope" (pending change
     configurable-table-translation) owns WHICH chunks are translated, this capability owns
     the SHAPE of a table answer. -->

## Impact

- **Code:** new `tableguard.py` (validation/conversion helpers), `process.py` (both processors
  share one finalize step), new root tool `repair_tables.py`. `call.py`, `store.py`,
  `collect.py` and the renderers are unchanged.
- **Tests:** new `tests/test_tableguard.py` plus one orchestration case with a stubbed model
  client in the same file; the existing suite keeps passing.
- **Docs:** one domain-context line in `openspec/project.md`.
- **Data:** no schema or pickle change, no migration required. Existing stores can be repaired
  with the new tool; a repaired chunk is stored as ordinary HTML, and fully re-translating a
  chunk continues to work through the normal force-redo path.
- **Dependencies:** none added; the Markdown-to-HTML conversion uses the Markdown library the
  project already depends on.
- **Cost:** at most one extra model request per damaged table (0 in runs whose answers are
  already HTML; 10 of 41 in the worst observed run).
