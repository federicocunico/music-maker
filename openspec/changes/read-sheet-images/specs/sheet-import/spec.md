# Spec Delta

## ADDED Requirements

### Requirement: Import pictures of a sheet
The system SHALL accept a PDF whose pages are pictures, a PDF that mixes pages with strokes and pages that are pictures, and PNG and JPEG files. Several picture files given together SHALL become the pages of one sheet, in the order of their names. The system SHALL say which pages it reads as pictures.

#### Scenario: PDF printed as an image
- **WHEN** the user imports a PDF whose pages each hold one picture of a clean sheet
- **THEN** a song is created and read like any other sheet

#### Scenario: Cutting of a tab
- **WHEN** the user drops one PNG that shows two lines of staff and tab
- **THEN** a song of those lines is created

#### Scenario: Long picture of many lines
- **WHEN** the user imports one picture that is several times as high as it is wide
- **THEN** it is cut into pages between two systems, and no staff is cut

#### Scenario: Pages as separate files
- **WHEN** the user drops `page 1.png`, `page 2.png` and `page 10.png` together
- **THEN** one song with three pages is created, in that order

### Requirement: Refuse pictures that cannot be read
The system SHALL refuse a picture in which no staff is found, whose staves have fewer pixels than the rules need, or whose staff lines are tilted, broken or shaded as on a scan or a photograph, or whose print is too pale or light on dark. It SHALL say which of these it is and what to do instead. A picture beyond the limits of size SHALL be refused before it is unpacked.

#### Scenario: Too small
- **WHEN** the lines of the staves are fewer than 8 pixels apart
- **THEN** the system says that the picture is too small and how large it should be

#### Scenario: Light on dark
- **WHEN** the picture shows white notes on black
- **THEN** the system says that only dark notes on light paper can be read

#### Scenario: Pale print
- **WHEN** the notes are light grey on white
- **THEN** the system says that the print is too pale and asks for black on white

#### Scenario: Small file that unpacks to a huge picture
- **WHEN** a file of a few kilobytes holds a picture beyond the limits
- **THEN** it is refused without being unpacked, and no project is created

#### Scenario: Photograph of a page
- **WHEN** the user imports a photograph of a printed sheet
- **THEN** the system says that only clean exports can be read, and creates no project

#### Scenario: Some pages only
- **WHEN** one page of several cannot be read
- **THEN** the others are read, and the bars missing there are a place to check
