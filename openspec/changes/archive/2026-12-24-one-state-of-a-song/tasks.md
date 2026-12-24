# Tasks

## 1. Guard

- [x] 1.1 Test with the fingerprints of every step for each combination of options, taken from `main`
- [x] 1.2 Record the state of the owner's real songs before the change, to compare at the end

## 2. One state

- [x] 2.1 `Stage.answer`, `Pipeline.steps` and `Pipeline.ahead`; `run`, the terminal's `status`, `checkpoints.load`, the studio's summary and `consequences` use them; `affected`, `open_question` and `first_stop` removed. Tests: answer that no longer fits, harmony step, corrected rhythm, question already passed
- [x] 2.2 `Stage` carries its title and whether the tab needs it; `TITLES`, `OPTIONAL` and `CHECKPOINTS` as separate lists removed
- [x] 2.3 The tab's review and the evaluation read the parts answer in force. Tests with an answer that no longer fits

## 3. One place for choices

- [x] 3.1 `settings.py`, used by the terminal, the studio, the stages and the evaluation; the worker takes only the song. Tests: unknown values refused in the same words by both, omitted ones kept
- [x] 3.2 "Decide alone" saved with the song; a corrected answer of a finished song processes it to the end. Test through the studio for each of the three questions
- [x] 3.3 Models settled when a run starts and remembered. Tests: offline listing with no request, `--fallback` kept by the studio, offline run of a finished song keeps its notes
- [x] 3.4 The evaluation uses the song's own steps and never works in the folder of a song whose choices differ. Tests: split song, fast song

## 4. One recording for each part

- [x] 4.1 `stems.heard_on` used by the questions, the tab and the terminal's hints; the pages' three rules removed. Tests: split, lead removed, second guitar added

## 5. Server and pages

- [x] 5.1 Jobs and live updates known by the song's folder
- [x] 5.2 `contract.ts` generated and checked; `api.ts` takes its lists of names from it; `npm test` checks types

## 6. Verification

- [x] 6.1 All tests, lint, types, build and browser tests
- [x] 6.2 The real songs have the same state as before
- [x] 6.3 An independent reviewer tries to break it
