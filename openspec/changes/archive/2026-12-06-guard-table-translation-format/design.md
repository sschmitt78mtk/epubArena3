# Design

## Context

See `proposal.md` for motivation. The state that shapes the approach:

- `process.py` obtains exactly one answer per chunk from the model layer in **two** places:
  the nested `process_chunk` inside `Processor._do_async_impl` and the overridden
  `process_chunk` of `ProcessorMultiSource._do_async_impl`. Both then apply the
  `allowLongAnswer` word-count rule and store the answer.
- `call.py` builds a request purely from a `Promptset`: `system_message` as the system role and
  `prePrompt + instruct_text + postPrompt` as the user role
  (`request_async(instruct_text, promptset, max_token_override=0)`). A `simulate` flag returns
  a fixed placeholder string. The run's token budget (`prompt.maxNewToken`, tripled when
  `allowLongAnswer` is set) is already computed in `_do_async_impl`.
- `store.py` `Publication` inserts `chunk_item.content` verbatim for `table` chunks in
  `genHTML`, `genHTML_SideBySide` and `htmlp`, so any wrong shape is published verbatim.
- A Markdown library with a `tables` extension is already a dependency (`store.py` renders text
  chunks with it, `md2epub.py` converts Markdown with it).
- Observed reality in a stored book: 10 of 41 tables were Markdown pipe tables while 31 of 41
  were HTML, from the same model and promptset; the affected and unaffected tables share the
  same structure, and the promptset in question embeds a Markdown pipe table in its system
  message. One stored table had also lost rows relative to its source.

Constraints: pickle state stays loadable, the model layer stays provider-agnostic, log messages
stay German, user prompt data is not edited.

## Goals / Non-Goals

**Goals:**
- One choke point that guarantees a stored `table` chunk holds an HTML table.
- No damaged table markup in any publication path, without touching the renderers.
- Repairable existing stores with no model cost.
- Failures are visible per chunk instead of silent.

**Non-Goals:**
- Editing prompt data (`data/cfg/prompts.json`) — deliberately out of scope per user decision.
- Reconstructing genuine `rowspan`/`colspan` that Markdown cannot express.
- Rendering Markdown inside the publishers, or validating answers for non-table chunks.
- Automatically re-translating flagged chunks.

## Decisions

### D1: Guard where the answer enters the store, not where it is rendered
The answer is normalized once in `process.py`; `store.py`, the side-by-side comparison and the
EPUB/Markdown publishers keep inserting stored content verbatim.
*Alternative rejected:* converting Markdown in each renderer — it would mask the defect, leave
the stored data wrong, and multiply the places that must stay consistent.

### D2: One shared step for both processors
A single `Processor._finalize_answer(...)` (used by `Processor._do_async_impl` and inherited by
`ProcessorMultiSource._do_async_impl`) owns the ladder. The two answer sites already duplicate
their surrounding logic, so one shared entry point is the only way to keep them from drifting —
the same reasoning as the shared skip-set helper.

### D3: Escalation ladder instead of a single reaction
1. accept the answer when it contains table markup;
2. otherwise strip code fences and surrounding prose and accept the result if it contains table markup;
3. otherwise retry **once** with a strict "HTML only" instruction;
4. otherwise convert a Markdown pipe table in the best available answer to HTML;
5. otherwise store the source content and record an error naming the chunk.
Rationale: a retry preserves the model's own translation best; the conversion is a free,
deterministic safety net; the fallback never publishes broken markup and never loses a
translation silently. A retry loop is excluded by construction (exactly one retry).

### D4: The retry reuses the run's promptset as a copy plus an instruction
The retry passes `copy.deepcopy(self.prompt)` with the strict instruction appended to
`system_message` and the run's already-computed token budget as `max_token_override`.
*Alternatives rejected:* adding a parameter to the model layer (touches the provider-specific
code for no behavioural gain); editing the stored promptset (out of scope by user decision).

### D5: Detection is structural, so the guard can never fire on data it does not understand
The guard only acts when the chunk type is `table` **and** the source content contains a table
element, and treats "answer contains no table element" as the trigger. A `table` chunk whose
source is not HTML (legacy or Markdown-derived stores) is passed through untouched.

### D6: Row loss is reported, not repaired and not retried
Markdown cannot express merged cells, and a shortened answer means content is missing. Such a
chunk is stored and reported with its id, so the user can re-translate exactly that chunk
(`ce_start = ce_stop = <id>` with force-redo). Treating row loss as "broken" would allow a
repair loop on a table the model cannot express in the requested format.

### D7: The conversion is conservative and must prove itself
The converter is only accepted when its output contains a table element. It trims the answer to
the pipe block, inserts a blank line before that block when necessary (the Markdown parser needs
the table to start a block — this exact shape occurs in a real store), and unwraps a single
enclosing paragraph. Anything else yields "no result" and leads to the fallback.

### D8: Existing stores are repaired by a tool, not by re-running the model
`repair_tables.py` converts stored Markdown table answers to HTML with the same helper as the
pipeline: dry run by default, `--apply` to write, a `*.pkl.bak` backup before writing, a
per-chunk report (`converted` / `row-loss` / `unconvertible`) and a hint for the chunks that
need re-translation. Re-translating whole books costs real API budget, and the model's
translation is already present in the store, so converting is the cheaper and more faithful fix.

### D9: Simulation mode is skipped
The model layer's simulation flag returns a placeholder answer; the ladder would treat it as
unrepairable and fill the error log. The guard is therefore skipped in simulation mode.

## Risks / Trade-offs

- **Model keeps answering Markdown even after the retry** → the conversion catches it; what
  cannot be converted falls back to the source and is reported per chunk.
- **Conversion could mangle content** (pipes inside cells, embedded HTML, prose around the
  table) → conversion is only accepted when it yields a table element, the row count is
  compared afterwards, an already-HTML answer is always preferred, and unit tests cover fences,
  prose, pipes in cells and the no-result case.
- **One extra request per damaged table** → bounded to one, and only for answers that are
  already broken (0 in runs whose answers are HTML; 10 of 41 in the worst observed run).
- **HTML output is longer than Markdown, so a retry can truncate a long table** → the retry
  reuses the run's budget (already tripled for translation prompts); an answer that still
  contains a table element is accepted, and the row check flags missing rows.
- **Legacy stores whose content is not HTML** → the guard cannot judge them, the repair tool
  reports them as `unconvertible`, and their content stays untouched.
- **Multi-source mode merges several sources into one request** → the same shared step runs
  there, because the requested answer shape is identical.

## Migration Plan

No data migration. New processing runs are guarded automatically. For an already translated
book: run the repair tool in dry-run mode, review the report, apply it, then re-publish
(publish-only) so the side-by-side comparison and the EPUB are regenerated from the repaired
store; re-translate the chunks the report flags for row loss. Rollback is reverting the code —
repaired content is ordinary HTML and stays valid.

## Open Questions

- Whether the side-by-side comparison should visually mark chunks that were repaired or flagged
  (rendering-only, no spec change).
- Whether the retry instruction should later become an editable per-promptset field instead of a
  fixed string.

