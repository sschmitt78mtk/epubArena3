# Design

## Context

See `proposal.md` - Why. The state that shapes the approach:

- `Publication.genHTML_SideBySide` (`store.py:222-286`) renders one `<table id="translationstable">`
  for `[estore.source] + estore.translations` (`epubArena3.py:79-80`). Text and table chunks emit
  one `td.translation` per project; `heading` and `image` chunks emit a single full-width
  `<th colspan=N>` built from `translation_projects[0]` only, so no translated heading is present.
- The column selection is client-side state only: `templates/defaultsbs.js` toggles the class
  `hidden` (`defaultsbs.css:51-53`, `display: none`) on `td.translation` cells by index and
  rewrites `--translation-width` plus `th[colspan]`. `display: none` applies to print too, so
  deselected columns are already absent from the printout - but nothing in the DOM records how many
  columns are visible.
- CSS and JS are inlined into every generated file (`Publication._loadcss`, `store.py:294-300`).
  There is no external stylesheet and no `@media print` rule anywhere in the project.
- With `config.cfg.translate_heading` on, a translation's heading chunks store
  `source (translation)` (`process.py:147-173`); that bilingual text is what the renderer has.
  Verified in a real store (`data/pkl/haekel.epub.pkl`, chunk 11:
  `'BEGINNER TIP (TIPP FÜR ANFÄNGER)'`).
- The trailing metadata row (`store.py:276-279`) is emitted as bare `<td>` elements with a closing
  `</tr>` and no opening `<tr>`.

Constraints: the on-screen comparison must not change (user decision), chunk ids must stay visible
in print (user decision), no pickle/config/JSON change, no new dependency, and
`templates/defaultsbs.css` stays the only style source for this output.

## Goals / Non-Goals

**Goals:**
- Print output driven by the reader's current column selection, with no script and no extra click.
- Translated headings reach paper without touching the screen view.
- One stylesheet block, one renderer touch, no data change.

**Non-Goals:**
- Changing the stored `source (translation)` heading format or the EPUB/Markdown headings.
- A separate print/PDF artifact, route or UI button.
- Changing the on-screen layout, the navigation bar or the compare highlighting.
- Printed page numbers or running headers (not expressible in Chrome/Firefox CSS).

## Decisions

### D1: Print rules live in `templates/defaultsbs.css`, inside `@media print`
*Alternatives rejected:* linking an external stylesheet - the published file must stay
self-contained and printable offline; generating a second print-optimised HTML file - it would
duplicate `genHTML_SideBySide`, and the reader's column selection exists only in the open page.

### D2: The layout mode is selected with CSS only, via a named page and `:has()`
`@page { size: portrait }`, `@page sbs-landscape { size: landscape }` and
`html:has(#translationstable td.translation:nth-child(n+2):not(.hidden)) { page: sbs-landscape }`.
Only the orientation descriptor is set, never a paper length, so a Letter user keeps Letter.
*Alternatives rejected:* a `beforeprint` handler setting a class - it would make printing depend
on JavaScript; always landscape - wrong for the single-column case. A browser without `:has()`
drops the rule and prints portrait, which the spec records as the safe fallback.

### D3: Borders and separators need no mode detection
Print removes every table border and re-adds a separator between *visible* neighbours:
`#translationstable, #translationstable td, #translationstable th { border: none }` and
`td.translation:not(.hidden) + td.translation:not(.hidden) { border-left: 0.4pt solid #888 }`.
A plain sibling selector would also match a hidden first cell and leave a stray border in the
single-column case, so only the orientation needs `:has()`. The `border="1"` table attribute is a
presentational hint and therefore loses to author CSS without `!important` - and keeping the
attribute in place means the screen view keeps its borders.

### D4: Translated headings come from a print-only row of `td.translation` cells
Each heading chunk additionally emits `tr.headingrow-print` holding one `td.translation` per
project with that project's own heading (heading level taken from the source chunk); the existing
merged `th colspan` row stays for the screen and is hidden in print. The cells must be `td` and not
`th`: `toggleColumn()` (`defaultsbs.js:4-21`) hides only `td` cells carrying the class
`translation`, so a `th` would print the heading of a deselected column.
*Alternative rejected by user decision:* converting the merged row itself to per-column cells -
that would change the on-screen view.

### D5: The print-only rows are revealed with row-level display rules
Screen keeps `tr.headingrow-print, thead.printhead { display: none }`; print sets
`tr.headingrow-print { display: table-row }` and `thead.printhead { display: table-header-group }`.
Never `display: table-cell` on those cells inside the print block: `td.<class>` (0,1,1)
out-specifies `.hidden` (0,1,0) and would print deselected columns.

### D6: Bilingual headings are reduced at render time only
A heading whose stored text has the shape `<original> (<translation>)` is displayed in the print row
as the parenthetical part only. Display-only, no data rewrite: the stored text also feeds
`Chunk.htmlp()` for the EPUB, so changing it would invalidate existing stores and alter the
EPUB/Markdown headings (explicitly out of scope).

### D7: Column labels are a print-only `thead` row
`thead.printhead` holds one `td.translation` per project with `modelname (n)` - a `td` again so the
existing toggle hides it, and a `thead` so the labels repeat on every printed page. On screen the
labels stay in the navigation bar, which print hides.

### D8: Chunk ids stay in the printout by explicit decision
`cs.chunkid` keeps its styling in print; the print block must not hide it, so a printed page can be
matched against the store and the error log.

### D9: The metadata row becomes well-formed and is hidden in print
The trailing row is wrapped in `<tr class="inforow">` (fixing the current stray cells) and
`tr.inforow` is hidden in print, so promptset and word counts stay available on screen only.

### D10: `templates/defaultsbs.js` is not touched
The existing toggle already keeps deselected columns out of the printout, the new rows use `td`, and
the layout mode is CSS-only. Leaving the script alone keeps the screen page's behaviour identical
and avoids a new failure mode.

## Risks / Trade-offs

- **Browser without `:has()`** -> prints portrait instead of landscape; the fallback is spec'd
  behaviour, and landscape is a convenience rather than a necessity.
- **The stylesheet is inlined into each generated file** -> existing books get print support only
  after a republish (`publish_only`); nothing regresses before that.
- **`break-inside: avoid` can push whitespace onto the previous page** -> applied only to image
  rows, embedded tables and the print-only heading rows; text rows may still break, as today.
- **Three or more visible columns get narrow in landscape** -> nothing CSS can do; the reader
  controls the selection.
- **Compare highlighting is an inline background colour** -> printers usually drop backgrounds, so
  the highlighting may not appear on paper; documented, not changed.
- **Very large comparison files (up to ~15 MB, hundreds of embedded images) stay slow to print** ->
  the print caps only reduce the drawn size of an image, not the file.
- **Print-only heading row could be lost in a hand-edited file** -> then that heading disappears
  from print only, while screen stays correct; both rows come from the same generator.

## Migration Plan

No data migration. Implement the `@media print` block plus the print-only rows, then assert the
generated markup and the inlined CSS in tests. For an existing book run the pipeline with
`publish_only` (and the desired chunk range) to regenerate `<book>.epub_SBS.html`, then print.
Rollback is reverting the two changed files; generated HTML files are static output and can be
regenerated at any time.

## Open Questions

- Whether the comparison highlight should move from a background colour to a print-visible
  decoration (underline or dotted border) so it survives printing.
- Whether a print button or an explicit orientation override should later be added to the
  navigation bar.

