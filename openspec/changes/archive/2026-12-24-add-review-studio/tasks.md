# Tasks

## 1. Foundations

- [x] 1.1 Prove playback: stems and a rendered click on one clock, alphaTab cursor following, half speed with pitch preserved; verify drift stays below 20 ms over three minutes
- [x] 1.2 Create `web/` with Vue, Vite and alphaTab 1.8.0, and copy the its-mytabs modules with `THIRD_PARTY.md`; verify the copied editor tests pass
- [x] 1.3 Design the studio screens (library, progress, three checkpoints, review) with Claude's design skill, as the user asked, before building any of them; verify the user has approved the design
- [x] 1.4 Add `studio` and `dev` Makefile targets and extend setup to install and build `web/`; verify on a fresh clone from PowerShell and Git Bash

## 2. Server

- [x] 2.1 Implement project listing, import and range-enabled audio serving with loopback binding and Host/Origin checks; verify path traversal and foreign origins are refused
- [x] 2.2 Implement the job queue, child process, cancel and progress events; verify with fake stages that cancel keeps completed stages, frees the process and a second job waits
- [x] 2.3 Implement reading proposals, writing decisions and listing affected stages; verify a decision made in the terminal appears through the server and the reverse

## 3. Extraction in the browser

- [x] 3.1 Build the song library, import and run options; verify with a browser test that a dropped file creates a project
- [x] 3.2 Build the progress view; verify with a browser test that a reload keeps state and an error shows its reason
- [x] 3.3 Build the lineup checkpoint with stem playback; verify add, remove, rename and confirm in a browser test
- [x] 3.4 Build the rhythm checkpoint with waveform, click, downbeat and half/double tempo; verify the saved decision in a browser test
- [x] 3.5 Build the parts checkpoint with per-group playback and assignment; verify a guitar/winds reassignment reaches the arranged score
- [x] 3.6 Build reopening of decisions with the list of affected stages; verify nothing runs before confirmation

## 4. Review and editing

- [x] 4.1 Build the score view with mixer, navigator, transport and loop; verify solo, mute and loop in a browser test
- [x] 4.2 Show doubtful notes and step through them; verify they can be told apart in a greyscale screenshot
- [x] 4.3 Implement accept, reject and restore candidate; verify a restored note gets a valid string and fret
- [x] 4.4 Connect the editor and add moving notes between tracks with undo; verify pitch and timing are kept and bars stay complete
- [x] 4.5 Implement saved versions and exports; verify a rerun leaves edits untouched and exported files contain them
- [x] 4.6 Add the studio to the README with a screenshot; verify the described steps work as written

## 5. Integration checks

- [x] 5.1 Take the sample song from import to exported `.gp` using only the browser, changing at least one answer at each checkpoint; verify the changes appear in the file
- [x] 5.2 Open a song of at least eight minutes; verify playback stays in sync and record memory use
