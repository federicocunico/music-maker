# Spec Delta

## ADDED Requirements

### Requirement: Time for pages that are pictures
The system SHALL estimate a page that is a picture apart from a page with strokes, and SHALL learn both from the sheets read on this computer.

#### Scenario: Pictures take longer
- **WHEN** a sheet of ten pictures is started on a computer that has read only pages with strokes
- **THEN** the estimate is longer than for ten pages with strokes
