# side-by-side-comparison Specification

## Purpose
Define the side-by-side comparison output that shows the original content next to each
translation, including how table chunks are displayed.

## Requirements

### Requirement: Table chunks shown for every column
In the side-by-side comparison, each `table` chunk SHALL render that column's own
content, and each `pre` chunk SHALL render its raw content. When a translation column
has no content for a chunk, the original content MUST be shown instead.

#### Scenario: Translated table displayed
- **WHEN** a table chunk has a translation and table translation is enabled
- **THEN** the translation column shows the translated table content

#### Scenario: Untranslated table falls back to original
- **WHEN** a table chunk has no translation (for example, table translation is disabled)
- **THEN** the translation column shows the original table content
- **AND** the original column still shows the original table content
