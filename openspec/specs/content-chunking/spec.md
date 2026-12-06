# content-chunking Specification

## Purpose
Define how extracted EPUB content is classified into typed chunks and how heading
markup inside tables is normalized, so downstream stages can treat tables and code
differently and never mistake a table heading for a structural heading.

## Requirements

### Requirement: Typed content classification
The system SHALL assign every extracted content chunk exactly one type. Real HTML
tables MUST be typed as `table`; preformatted blocks (`<pre>`) and source-code
paragraphs (`<p class="source-code">`) MUST be typed as `pre`, distinct from tables.

#### Scenario: Table classified as table
- **WHEN** a chapter contains a `<table>` element
- **THEN** the chunk produced for it has type `table`

#### Scenario: Preformatted block classified as pre
- **WHEN** a chapter contains a `<pre>` element
- **THEN** the chunk produced for it has type `pre`

#### Scenario: Source-code paragraph classified as pre
- **WHEN** a chapter contains a `<p class="source-code">` paragraph
- **THEN** the chunk produced for it has type `pre`

### Requirement: Headings inside tables render as bold text
The system SHALL represent any heading element (`<h1>`–`<h6>`) located inside a
table as bold (`<b>`) text, so that table headings are never rendered as structural
headings or chapter headings in any stored chunk or published output.

#### Scenario: Heading inside a table becomes bold
- **WHEN** a `<table>` contains an `<h2>` cell
- **THEN** the stored table chunk contains `<b>` in place of the heading tags
- **AND** no heading element remains inside the table content

#### Scenario: Heading outside a table is unchanged
- **WHEN** a heading appears outside any table
- **THEN** it is still classified as a `heading` chunk with its original level

### Requirement: Chapter title ignores headings inside tables
The system SHALL derive a chapter title only from heading elements that are not
descendants of a table.

#### Scenario: Only heading is inside a table
- **WHEN** a chapter's only `<h1>` is inside a table
- **THEN** that heading is not used as the chapter title

#### Scenario: Table heading before a real heading
- **WHEN** a chapter has an `<h1>` inside a table and a later `<h1>` outside it
- **THEN** the chapter title is derived from the heading outside the table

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
