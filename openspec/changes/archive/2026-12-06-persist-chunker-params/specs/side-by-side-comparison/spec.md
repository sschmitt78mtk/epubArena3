# Spec Delta

## ADDED Requirements

### Requirement: Chunker settings shown in the comparison
The side-by-side comparison SHALL name the book's stored `chunker_maxp` and `chunker_maxwords`
in the info row of the original column. When the store holds no chunker settings, it MUST state
that they are unknown.

#### Scenario: Settings known
- **WHEN** the comparison is generated for a book whose store holds `chunker_maxp` 10 and `chunker_maxwords` 200
- **THEN** the original column's info row shows both values

#### Scenario: Settings unknown
- **WHEN** the comparison is generated for a book whose store holds no chunker settings
- **THEN** the original column's info row states that the chunker settings are unknown
