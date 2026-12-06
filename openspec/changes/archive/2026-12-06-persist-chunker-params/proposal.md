# Proposal

## Why

The chunker settings (`chunker_maxp`, `chunker_maxwords`) live only in the global configuration.
A book is chunked once, with whatever values the configuration holds at that moment, and later
runs reuse the stored chunks. After switching books, the GUI therefore shows settings that may
have nothing to do with how the loaded book was actually chunked, and the side-by-side
comparison gives no hint either. Changing the values in the GUI has no effect on a book that is
already chunked unless it is re-read.

## What Changes

- **The store remembers its chunker settings.** When a book is chunked, the `chunker_maxp` and
  `chunker_maxwords` used are saved in that book's store (`Mainstore`). Re-reading the book
  (`reload_epub`) overwrites them with the values used for the new chunking.
- **Loading a book restores them.** When a book is uploaded, selected or restored at GUI start
  and its store holds chunker settings, those values are written into the active configuration,
  so the GUI shows the settings the book was chunked with.
- **The side-by-side comparison shows them.** The info row of the original column names the
  chunker settings of the book, or states that they are unknown.
- **Old stores keep working.** Stores saved before this change carry no settings; loading one
  leaves the configuration unchanged and the comparison shows "unknown". No migration.
- **Not changed:** the chunking algorithm, the GUI template (no extra hint), the per-translation
  info, and the global `laststate.pkl` format.

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `content-chunking`: add that the chunker settings used for a book are stored with the book
  and restored into the configuration when the book is loaded.
- `side-by-side-comparison`: add that the comparison names the chunker settings of the book.

## Impact

- **Code:** `store.py` (new `Mainstore` attributes, a helper that applies them to the
  configuration, one line in the side-by-side info row), `epubArena3.py` (record the settings
  when chunking), `gui3.py` (call the helper at the three book-loading sites).
- **Tests:** new cases for storing, restoring, legacy stores and the comparison output.
- **Data:** stores gain two attributes; older pickles stay loadable via defaulted attribute
  access. No migration.
- **Dependencies:** none.
