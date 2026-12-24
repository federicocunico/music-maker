# guitar-part-separation Specification

## Purpose

Separates several guitars in one recording into distinct parts, with the user deciding when the evidence is ambiguous.

## Requirements

### Requirement: Propose guitar parts
When the lineup contains several guitars, the system SHALL propose a division of guitar notes using stereo position, tone, register and melodic continuity.

#### Scenario: Two panned guitars
- **WHEN** two guitars play different parts on opposite sides of the stereo image
- **THEN** two guitar tracks are proposed, one for each side

#### Scenario: Single guitar
- **WHEN** the lineup contains one guitar
- **THEN** its notes stay in one track

### Requirement: Leave ambiguous passages to the user
The system SHALL mark passages it cannot divide reliably and SHALL keep them in one part until the user decides.

#### Scenario: Doubled guitars
- **WHEN** two guitars play the same notes in unison
- **THEN** the passage is marked as doubled, and the user can copy it to both parts or keep it in one

### Requirement: Correct a division
The system SHALL let the user swap, merge or reassign guitar parts by bar range without changing the notes.

#### Scenario: Swapped parts
- **WHEN** guitar 1 and guitar 2 are exchanged in the chorus
- **THEN** the user can swap them for those bars in one action
