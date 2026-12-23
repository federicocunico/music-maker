# Tasks

## 0. Required choices

- [x] 0.1 Start with no accuracy and no way of handling doubts selected, refuse to start without both, and say what is missing; verify with page tests, type check and build, and make both choices in the browser test

## 1. Model

- [x] 1.1 Read the model's licence terms and confirm the project may download and use it; verify the finding is written in the design, and stop the change if it may not
- [x] 1.2 Add the model to the registry and a module that splits a guitar track; verify with a test on a small stand-in model, and that a changed file is refused

## 2. Pipeline

- [x] 2.1 Add the `lead_rhythm` stage for songs with the feature on; verify by test that a song without it keeps every fingerprint it has today
- [x] 2.2 Propose lead and rhythm guitar only when a lead is heard; verify with tests for both cases
- [x] 2.3 Share guitar notes by the two tracks; verify with a test that solo notes go to the lead and that removing the lead part keeps every note
- [x] 2.4 Ask the lineup again when the feature changes for a song; verify saved tab versions are still there

## 3. Studio

- [x] 3.1 Add the experimental section to the home page and send the choice with the run; verify with page and API tests
- [x] 3.2 Let the lineup question play the lead and rhythm tracks alone; verify with a page test
- [x] 3.3 Describe the feature, its limits, download and licence in the README; verify against what was built

## 4. Real songs

- [ ] 4.1 Run a song with a solo over rhythm, one with a single guitar and no solo, and one with a solo and no rhythm; verify the parts proposed for each, set the threshold, and record the results in `docs/evaluation.md`

## 5. Source link

- [x] 5.1 Keep the link with a song added from one and show it on the song's page; verify with import and page tests

## 6. Delete a song

- [x] 6.1 Delete a song from the list after a confirmation, refusing while it is processed; verify with API and page tests
- [x] 6.2 Show each listed song's size on disk; verify with API and page tests
- [x] 6.3 Remove at start what a deletion cut short left; verify with an API test
