# Spec Delta

## ADDED Requirements

### Requirement: Chunker settings are stored with the book
When the system chunks a book, it SHALL store the `chunker_maxp` and `chunker_maxwords` values
used for that chunking in the book's store. Re-reading the book SHALL replace the stored values
with the ones used for the new chunking.

#### Scenario: First chunking records the settings
- **WHEN** a book is chunked with `chunker_maxp` 10 and `chunker_maxwords` 200
- **THEN** the saved store of that book holds `chunker_maxp` 10 and `chunker_maxwords` 200

#### Scenario: Re-reading replaces the settings
- **WHEN** a book chunked with `chunker_maxwords` 200 is re-read with `chunker_maxwords` 350
- **THEN** the saved store holds `chunker_maxwords` 350

### Requirement: Stored chunker settings are restored on load
When a book is loaded in the GUI (uploaded, selected, or restored at start) and its store holds
chunker settings, the system SHALL set the active configuration's `chunker_maxp` and
`chunker_maxwords` to the stored values. When the store holds no chunker settings, the active
configuration MUST stay unchanged.

#### Scenario: Settings restored
- **WHEN** a book whose store holds `chunker_maxp` 10 and `chunker_maxwords` 200 is selected
- **THEN** the GUI shows `chunker_maxp` 10 and `chunker_maxwords` 200

#### Scenario: Store without settings
- **WHEN** a book whose store was saved before chunker settings were recorded is loaded
- **THEN** the store loads without error
- **AND** the configured chunker settings stay as they were
