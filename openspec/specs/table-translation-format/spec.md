# table-translation-format Specification

## Purpose
Keep translated table chunks in HTML form. A model that answers a table request with Markdown
instead of HTML must not be able to push broken table markup into a published book, and tables
that lost rows must be visible to the user instead of silently published.

## Requirements

### Requirement: Table answers are verified before storing
The system SHALL verify that an answer for a `table` chunk contains an HTML table element
before storing it, but only when the chunk's own source content contains an HTML table element.
A chunk of any other type MUST be stored without this verification.

#### Scenario: HTML answer accepted
- **WHEN** the answer for a table chunk already contains a `<table>` element
- **THEN** it is stored as received
- **AND** no additional model request is made for that chunk

#### Scenario: Non-table chunk untouched
- **WHEN** a `text`, `heading`, `image` or `pre` chunk is processed
- **THEN** its answer is stored without any table-format verification

### Requirement: A non-HTML table answer is retried once
When the answer for a table chunk contains no table markup, the system SHALL repeat the request
exactly once with an added instruction to answer with the complete HTML table only and to avoid
Markdown table syntax. The retry MUST NOT be repeated.

#### Scenario: Retry returns HTML
- **WHEN** the first answer contains no table markup and the retried answer contains a `<table>` element
- **THEN** the retried answer is stored

#### Scenario: Retry returns no HTML
- **WHEN** neither the first nor the retried answer contains table markup
- **THEN** the system continues with the conversion step
- **AND** no further model request is made for that chunk

### Requirement: Markdown table answers are converted to HTML
When no answer for a table chunk contains table markup, the system SHALL convert a Markdown
pipe table from the answer into an HTML table containing the same cells and rows in the same
order, and SHALL store the converted HTML when the conversion yields a table.

#### Scenario: Markdown answer converted
- **WHEN** a table answer is a Markdown pipe table
- **THEN** the stored content is an HTML table with the translated cell text, row order and column order preserved

#### Scenario: Wrapped or prefixed answer converted
- **WHEN** the answer places the table inside a code fence or in front of prose text
- **THEN** the fence and the surrounding prose are removed and the remaining table is converted

### Requirement: Unrepairable table answers fall back to the source
When no HTML table can be obtained from the answer, the system SHALL store the chunk's original
source content, leaving that table untranslated, and SHALL record an error that names the chunk.

#### Scenario: Fallback keeps the original table
- **WHEN** neither the retry nor the conversion produced an HTML table
- **THEN** the stored chunk content equals the source content
- **AND** an error naming the chunk is recorded

### Requirement: Truncated table answers are retried once, then fall back to the source
When the answer for a table chunk contains an HTML table that was cut off (a `<table>` that is
not closed, or an answer ending inside a tag - typically the model hit its output-token limit),
the system SHALL record an error naming the chunk and repeat the request exactly once. A
complete HTML table from the retry SHALL be stored; otherwise the chunk's source content SHALL
be stored.

#### Scenario: Retry is complete
- **WHEN** the first answer is a truncated HTML table and the retry returns a closed table
- **THEN** the retried answer is stored

#### Scenario: Retry is truncated too
- **WHEN** both the first answer and the retry are truncated
- **THEN** the stored chunk content equals the source content
- **AND** an error naming the chunk is recorded

### Requirement: Publications close a truncated stored table
When a stored table chunk contains a truncated HTML table, every publication (side-by-side
comparison, HTML, EPUB, Markdown) SHALL drop the dangling partial tag and close all open
elements before inserting it, so content after the table keeps its place in the page. A
complete table SHALL be inserted unchanged. The offline repair tool SHALL report such chunks
as truncated and leave them unchanged.

#### Scenario: Rows after a truncated table keep their columns
- **WHEN** a side-by-side comparison is generated and one translation holds a truncated table
- **THEN** every following row still has the source in the first and the translation in the second column

### Requirement: Row loss in a stored table is reported
After an answer for a table chunk is stored, the system SHALL compare the number of rows in the
stored table with the number of rows in the source table and SHALL record an error naming the
chunk when rows are missing.

#### Scenario: Complete table
- **WHEN** the stored table has as many rows as the source table
- **THEN** no row-loss error is recorded

#### Scenario: Shortened table
- **WHEN** the stored table has fewer rows than the source table
- **THEN** an error naming the chunk is recorded
- **AND** the stored content is kept

### Requirement: Simulation runs are not affected
The system SHALL skip table-format verification while the model layer runs in simulation mode,
so dry runs do not accumulate format errors.

#### Scenario: Simulated answer
- **WHEN** the model layer is in simulation mode and a table chunk is processed
- **THEN** no retry, no conversion and no format error occur for that chunk

### Requirement: Existing stores can be repaired offline
The project SHALL provide a maintenance tool that finds `table` chunks in an existing store
whose content is not an HTML table, applies the same conversion, and reports a per-chunk
outcome. The tool MUST change nothing unless the run is explicitly applied, MUST create a
backup of the store file before writing, MUST NOT call a language model, and MUST leave an
unrepairable chunk unchanged.

#### Scenario: Dry run changes nothing
- **WHEN** the tool is run without applying
- **THEN** every affected chunk is reported
- **AND** the store file is byte-identical afterwards

#### Scenario: Applied run repairs and backs up
- **WHEN** the tool is run with applying enabled
- **THEN** repaired chunks contain HTML tables in the store
- **AND** a backup of the previous store file exists

#### Scenario: Unrepairable chunk reported
- **WHEN** a stored table answer cannot be converted
- **THEN** the tool reports the chunk as needing re-translation
- **AND** that chunk's content is left unchanged
