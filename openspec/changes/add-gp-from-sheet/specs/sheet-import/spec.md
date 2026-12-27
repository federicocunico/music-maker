# Spec Delta

## Purpose

Defines which files can become a song as a sheet, what is kept of them, and how a file that cannot be read is refused.

## ADDED Requirements

### Requirement: Import a sheet
The system SHALL create a song project from a PDF exported by a notation program, SHALL leave the source file unchanged, and SHALL keep a copy of it in the project. The title SHALL be the one printed on the sheet, or the name of the file when none is found.

#### Scenario: Sheet from Guitar Pro
- **WHEN** the user imports a PDF exported by Guitar Pro with staff and tab
- **THEN** a project is created that holds the PDF, its number of pages and its title, and no recording

#### Scenario: Same sheet twice
- **WHEN** the user imports a file that already has a project
- **THEN** that project is opened and no second one is created

#### Scenario: From the terminal
- **WHEN** the user runs `music-maker run song.pdf`
- **THEN** the sheet is read and its Guitar Pro file is written

### Requirement: Refuse what cannot be read
The system SHALL refuse a file that is not a PDF, is damaged, is protected by a password, or has no staff on any page, and SHALL say which of these it is. It SHALL create no project then.

#### Scenario: Protected file
- **WHEN** the user imports a PDF that asks for a password
- **THEN** the system says so and creates no project

#### Scenario: Text document
- **WHEN** the user imports a PDF without any staff or tab
- **THEN** the system says that no staff was found and creates no project

#### Scenario: Page that is only a picture
- **WHEN** the staves of a PDF are part of a picture
- **THEN** the system says that such pages cannot be read, and that exporting the PDF again from the notation program solves it

### Requirement: Limits on the server
On the server, the system SHALL refuse a sheet of more than 100 pages, and SHALL stop reading a page that takes more than 60 seconds and a sheet that takes more than 15 minutes, with the reason. Sheets of different users SHALL take turns.

#### Scenario: Too many pages
- **WHEN** a user of the server imports a PDF of 300 pages
- **THEN** it is refused with the limit, and no project is created

### Requirement: A PDF that asks for too much
Everywhere, the system SHALL open a PDF in a process of its own, and SHALL end it when it takes more than 1 GB of memory or when the sheet holds more shapes, letters or points than sheet music can. The reason SHALL be shown, nothing else that is running SHALL be disturbed, and the sheet SHALL NOT be tried again by itself.

#### Scenario: A small file that unpacks to gigabytes
- **WHEN** a PDF of a few kilobytes is made so that it unpacks to several gigabytes
- **THEN** it is refused within seconds with the reason, and the studio goes on

#### Scenario: A later page asks for too much
- **WHEN** the first page is a sheet and a later one asks for more memory than allowed
- **THEN** the run fails with the reason and is not started again by itself

### Requirement: Sheets stay on the computer
The system SHALL read sheets on the local machine, without a graphics card, a model or a connection, and SHALL NOT upload them or what was read from them.

#### Scenario: Offline and without models
- **WHEN** a sheet is imported on a computer that is offline and has downloaded no model
- **THEN** its Guitar Pro file is written

#### Scenario: Run waiting for the graphics card
- **WHEN** another song is using the graphics card and a sheet is started
- **THEN** the sheet does not wait for it
