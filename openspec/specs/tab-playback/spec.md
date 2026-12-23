# tab-playback Specification

## Purpose
Lets the user start and stop the finished tab from the keyboard while working on it, wherever on the Tab page they last clicked.

## Requirements

### Requirement: Space plays and pauses
On the Tab page, Space SHALL play or pause the song from the cursor, also when a button, a link or a slider has the focus, and SHALL NOT activate or change that control.

#### Scenario: After muting a part
- **WHEN** the user clicks a mute button in the mixer and presses Space
- **THEN** the song plays and the part stays muted

#### Scenario: Stop while a button has the focus
- **WHEN** the song is playing, a speed button has the focus and the user presses Space
- **THEN** the song pauses and the speed stays the same

#### Scenario: Slider has the focus
- **WHEN** the user moves a volume slider and presses Space
- **THEN** the song plays or pauses

#### Scenario: Enter still presses the button
- **WHEN** a button has the focus and the user presses Enter
- **THEN** that button is pressed

### Requirement: Shift+Space plays from the bar
On the Tab page, Shift+Space SHALL play from the start of the current bar, also when a button, a link or a slider has the focus, and SHALL NOT activate that control.

#### Scenario: Button has the focus
- **WHEN** a button has the focus and the user presses Shift+Space
- **THEN** the song plays from the start of the current bar and the button is not pressed

### Requirement: Fields and dialogs keep Space
Space SHALL keep its usual meaning, without playing or pausing, in a text or number field, a list, a checkbox or a radio button, and while a dialog is open.

#### Scenario: Version list
- **WHEN** the list of versions has the focus and the user presses Space
- **THEN** the song does not start

#### Scenario: Open dialog
- **WHEN** a dialog is open and the user presses Space on one of its buttons
- **THEN** that button is pressed and the song does not start
