# translation-scope Specification

## Purpose
Define which chunk types the pipeline sends to the language model, so that code is
always preserved verbatim while table translation can be turned on or off by the user.

## Requirements

### Requirement: Code chunks are never translated
The system SHALL never send `pre` or `image` chunks to the language model, regardless
of configuration, and SHALL copy them through to the processed output unchanged.

#### Scenario: Pre chunk skipped
- **WHEN** processing a book that contains a `pre` chunk
- **THEN** no language-model request is made for that chunk
- **AND** the processed chunk content equals the source content

#### Scenario: Image chunk skipped
- **WHEN** processing a book that contains an `image` chunk
- **THEN** no language-model request is made for that chunk

### Requirement: Table translation is configurable
The system SHALL send `table` chunks to the language model only when the
`translate_tables` option is enabled. When it is disabled, `table` chunks MUST be
copied through to the processed output unchanged.

#### Scenario: Table translation enabled
- **WHEN** `translate_tables` is enabled and a `table` chunk is processed
- **THEN** a language-model request is made for that chunk
- **AND** the processed chunk content is the model's response

#### Scenario: Table translation disabled
- **WHEN** `translate_tables` is disabled and a `table` chunk is processed
- **THEN** no language-model request is made for that chunk
- **AND** the processed chunk content equals the source content

### Requirement: Table translation option in the web UI
The web UI SHALL provide a `translate_tables` checkbox in the configuration form. The
value MUST be persisted with the application configuration and MUST default to
disabled for a fresh configuration.

#### Scenario: Option shown in the form
- **WHEN** the configuration page is loaded
- **THEN** a `translate_tables` checkbox is present and reflects the current value

#### Scenario: Option default
- **WHEN** no configuration has been saved yet
- **THEN** `translate_tables` defaults to disabled
