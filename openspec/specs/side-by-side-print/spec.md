# side-by-side-print Specification

## Purpose
Make a published side-by-side comparison printable: the printed page carries the content of the
columns the reader selected, without the comparison controls and without the screen-only helper
rows, in a compact size that fits paper - while the on-screen view stays exactly as it is.

## Requirements

### Requirement: Printed output contains no comparison controls
A printed side-by-side comparison SHALL NOT contain the navigation bar, the column checkboxes or
the compare control.

#### Scenario: Controls absent from the printout
- **WHEN** a published side-by-side comparison is printed from a browser
- **THEN** no navigation bar, column checkbox or compare control appears on any printed page

#### Scenario: Controls still usable on screen
- **WHEN** the same file is viewed on screen
- **THEN** the navigation bar with its column checkboxes is visible and usable as before

### Requirement: Print layout follows the visible columns
The printed layout SHALL be derived from the selected columns: exactly one selected column prints
as a single-column document in portrait orientation without table borders and without column
labels; two or more selected columns print as a comparison table in landscape orientation with a
separator between neighbouring visible columns and a repeating label row naming each visible
column. The paper size MUST stay the printer default; only the orientation is chosen.

#### Scenario: One selected column
- **WHEN** exactly one column is selected and the file is printed
- **THEN** the pages are portrait
- **AND** no table border, column separator or column label is printed

#### Scenario: Several selected columns
- **WHEN** two or more columns are selected and the file is printed
- **THEN** the pages are landscape
- **AND** a separator divides neighbouring visible columns
- **AND** a label naming each visible column is repeated at the top of every page

#### Scenario: Deselected columns stay out of the printout
- **WHEN** a column is deselected
- **THEN** none of its content, headings or labels are printed

### Requirement: Every visible column prints its own heading
At the position of a heading chunk the printed output SHALL show each visible column's own
heading, so a translation column prints the translated heading and the original column prints the
original heading. On screen the merged, full-width heading row MUST stay unchanged.

#### Scenario: Translated heading printed
- **WHEN** a translation column is visible and the file is printed
- **THEN** that column's translated heading text is printed

#### Scenario: Original column keeps the original heading
- **WHEN** the original column is visible and the file is printed
- **THEN** the original heading text is printed in that column

#### Scenario: Bilingual stored heading reduces to the translation
- **WHEN** a stored heading has the shape `<original> (<translation>)`
- **THEN** printing that column shows the translation part only

#### Scenario: Screen heading row unchanged
- **WHEN** the file is viewed on screen
- **THEN** headings are shown once, merged across the table width, as before

### Requirement: Chunk ids are printed
Chunk id markers SHALL remain part of the printed output, so a printed page can be matched to the
store and the error log.

#### Scenario: Chunk id visible in the printout
- **WHEN** the chunk with id 12 is printed
- **THEN** the marker containing `12` is present in the printed output

### Requirement: The metadata row is not printed
The trailing row that carries promptset and word-count information SHALL NOT be printed, and it
MUST be emitted as a well-formed table row.

#### Scenario: Metadata absent from the printout
- **WHEN** a comparison file is printed
- **THEN** the promptset and word-count information appears on no printed page

#### Scenario: Metadata row is well-formed markup
- **WHEN** the comparison file is generated
- **THEN** the metadata row is emitted as a complete table row

### Requirement: Printed page is compact
The printed output SHALL use a compact type scale, page margins and image size caps so that
content fits the sheet instead of being scaled down by the browser.

#### Scenario: Images fit the sheet
- **WHEN** a page containing an image is printed
- **THEN** the image is printed within the printable width of the sheet

#### Scenario: Type sized for paper
- **WHEN** body text is printed
- **THEN** it is printed smaller than the on-screen size, with tighter paragraph spacing

### Requirement: Page breaks do not split key blocks
An image, a table or a heading SHALL NOT be split across two printed pages, and the content that
follows a heading MUST NOT be separated from it by a page break.

#### Scenario: Image kept together
- **WHEN** an image would otherwise fall across a page boundary
- **THEN** the whole image is moved to the next page

#### Scenario: Heading stays with its content
- **WHEN** a heading lands at the end of a page
- **THEN** the heading is moved to the next page together with the following content

### Requirement: Print rules travel with the published file
The print rules SHALL be contained in the generated comparison file itself, so printing needs no
network access and no external stylesheet. A file generated before this change MUST keep its
previous appearance.

#### Scenario: Offline printing
- **WHEN** a published comparison file is printed without network access
- **THEN** the compact print rules apply

#### Scenario: Older file unchanged
- **WHEN** a comparison file generated before this change is printed
- **THEN** it prints as it did before this change

### Requirement: Printing needs no extra interaction
Opening a published comparison file in a browser and using the browser's print function SHALL
produce the compact output without any additional interaction.

#### Scenario: Plain browser print
- **WHEN** the reader opens the file and triggers the browser's print function
- **THEN** the compact, control-free output is produced without clicking anything in the page

### Requirement: Safe fallback without layout-selection support
When the browser cannot select the layout from the current column selection, the printed output
SHALL still omit the comparison controls and print the visible columns in the default page
orientation.

#### Scenario: Unsupported selector
- **WHEN** a browser that cannot derive the layout prints the file
- **THEN** the controls are absent from the printout
- **AND** the visible columns are printed in the default orientation
