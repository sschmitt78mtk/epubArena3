# Design

## Context

- `config.cfg.chunker_maxp` / `chunker_maxwords` are set from the GUI form (`gui3.py`) and
  persisted globally in `laststate.pkl`.
- `epubArena3.run()` chunks the source only when `estore.source.finished` is false or
  `reload_epub` is set, creating `Chunker(cfg.chunker_maxp, cfg.chunker_maxwords)`, and then
  calls `estore.save()` (only if reading the EPUB produced no error).
- The GUI loads a book's store via `store.loadstore()` in three places: `upload_file`,
  `select_file` and `load_lastConfig`. All of them end by rendering or redirecting to the main
  page, which renders from `config.cfg.__dict__`.
- `Publication` holds `self.mainstoreproject`, so `genHTML_SideBySide` can reach the store.
- `pickle.load` restores `__dict__` without calling `__init__`; stores written before this change
  lack any new attribute.

## Goals / Non-Goals

**Goals:**
- A book's store records the chunker settings its chunks were produced with.
- Loading a book makes the GUI show those settings.
- The side-by-side comparison names them.
- Older stores load without error.

**Non-Goals:**
- A GUI hint that the values only matter with `reload_epub` (explicitly rejected: keep simple).
- Re-chunking automatically when the settings differ.
- Storing settings per translation.

## Decisions

### D1: Settings live on `Mainstore`
Two plain attributes `chunker_maxp` and `chunker_maxwords`, defaulting to `None`. They describe
the source chunking, which every translation shares through its chunk ids, so the store (not a
`Translation`) is the owner. *Alternative rejected:* attributes on `source` — it would mix
book-level metadata into the generic `Translation` class and its `info()`.

### D2: Record at the single chunking site
`epubArena3.run()` copies the configuration values into the store right where the `Chunker` is
created, before the existing `estore.save()`. A reload overwrites them; if the EPUB read fails,
the store is not saved, exactly as today.

### D3: One helper applies the settings to the configuration
`store.apply_chunker_params(estore)` writes both values into `config.cfg` when both are present
(read with `getattr(..., None)` so legacy stores are safe) and logs the restored values;
otherwise it does nothing. The three GUI loading sites call it right after `loadstore()`.
`select_file` already calls `save_lastConfig()` afterwards; `upload_file` and `load_lastConfig`
need no extra save, because the next form submit or run persists the configuration as before.

### D4: Comparison shows the settings in the original column's info cell
`genHTML_SideBySide` appends `chunker: maxp <X> | maxwords <Y>` to the first info cell, or
`chunker: unknown` when the store has no settings. No new parameter is needed (D1 + the existing
`self.mainstoreproject`).

## Risks / Trade-offs

- **Loading a book overrides values the user typed but did not run** → intended: the GUI should
  reflect the loaded book. A user who wants other settings changes them and re-reads the book.
- **Legacy stores show "unknown"** → accurate; re-reading the book records the settings.
- **`Publication` used with a store-like object lacking the attributes (tests)** → defaulted
  `getattr` covers it.

## Migration Plan

None. New chunking runs record the settings; old stores gain them on their next re-read.
Rollback is reverting the code; extra attributes in pickles are harmless.

## Open Questions

None.
