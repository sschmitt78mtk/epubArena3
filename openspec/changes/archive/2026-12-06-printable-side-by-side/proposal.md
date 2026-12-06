# Proposal

## Why

Printing a published side-by-side comparison (`data/output/<book>.epub_SBS.html`) is unusable:
the fixed navigation bar with the column checkboxes is printed onto the first page, headings
appear only in the original language — `Publication.genHTML_SideBySide` builds every heading row
from `translation_projects[0]` (the Original) — and images are sized in viewport units
(`max-height: 50vh`) with no print type scale. A reader who unchecks the Original to keep one
translation gets a paper copy full of controls, without translated headings.

## What Changes

- **Print stylesheet** (`@media print` in `templates/defaultsbs.css`): hides the navigation and
  its controls, applies a compact print type scale, caps image size to the page, removes table
  borders, and keeps images, tables and headings from being split across pages.
- **Two print modes, chosen by the current column selection.** Exactly one visible column prints
  as a book-like single-column document in portrait orientation (no table borders, no column
  labels). Two or more visible columns print as a compact landscape comparison table with a
  hairline separator between visible columns and repeating column labels. Only the orientation is
  set, so the paper size stays the printer default (A4, Letter, ...).
- **Translated headings become printable.** A print-only heading row carries one cell per
  project, so each column prints its own heading and unchecking the Original leaves translated
  headings. The current merged full-width source heading row stays for the on-screen view and is
  hidden in print. A stored heading of the shape `source (translation)` prints as the translation
  part only (display-only; nothing stored changes).
- **Print-only column labels.** A table header row with the model name per column, hidden on
  screen and repeated as a table header on every printed page.
- **Chunk ids stay in the printout** (explicitly kept, so a printed page can be matched against
  the log and the store).
- **Print chrome removed.** The trailing metadata row (promptset info and word counts) is not
  printed, and it is emitted as well-formed table markup instead of the current stray cells.
- **No JavaScript requirement.** The two modes are selected with CSS only, so a plain `Ctrl+P`
  in the already-open file produces the compact output; the existing checkbox handling already
  keeps unchecked columns out of the printout.
- **Not changed:** the on-screen appearance of the comparison, the inlined HTML/CSS/JS structure
  of the output file, stored content (no pickle or JSON change), the generated EPUB and Markdown,
  and the existing table-format guard.

## Capabilities

### New Capabilities
- `side-by-side-print`: define how the side-by-side comparison prints — control-free output, the
  two layout modes derived from the visible columns, printable translated headings, print-only
  column labels, kept chunk ids, and the page/border/break rules.

### Modified Capabilities
<!-- None: openspec/specs is empty (no deployed capability exists yet), and the on-screen
     requirements of "side-by-side-comparison" (pending change configurable-table-translation)
     are untouched by this change. -->

## Impact

- **Code:** `templates/defaultsbs.css` (new `@media print` block plus hidden print-only rows) and
  `store.py` (`Publication.genHTML_SideBySide`: print-only heading row, print-only column label
  row, well-formed metadata row). No JavaScript change is required.
- **Tests:** new `tests/test_publication_print.py` (class-based, builds a `Mainstore` in memory
  and asserts the generated markup and the inlined print CSS); the existing suite keeps passing.
- **Dependencies:** none added; pure CSS plus string generation.
- **Data:** no schema, pickle or config change, no migration.
- **Rollout:** the stylesheet is inlined into each generated file, so print support appears in a
  book only after it is re-published (a `publish_only` run). No behaviour changes before that.
- **Known limits:** printed page numbers and running headers come only from the browser's own
  print header/footer (CSS cannot add them in Chrome/Firefox); comparison highlights are inline
  background colours that a printer may omit; browsers without `:has()` fall back to portrait;
  very large comparison files (up to ~15 MB with hundreds of embedded images) stay large to print.
- **Out of scope:** a dedicated print/PDF output file or route, a print button in the UI, changing
  the stored `source (translation)` heading format or the EPUB/Markdown headings, and any change to
  the on-screen comparison layout.
