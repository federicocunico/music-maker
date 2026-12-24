# Design

## Context

An architecture review compared both ends of every duplicated fact, and two further reviewers tried to refute the main findings by running them with the stand-ins for the models. What was confirmed, with the user's view of it:

| Fact | Worked out in | Result |
|---|---|---|
| Which question is open | the pipeline, and `studio/songs.py` from the last finished step | After "decide alone", a corrected answer ends in "This song is not finished", and "Continue" does nothing |
| Which answer is in force | `Pipeline.run`, `Pipeline.status`, `checkpoints.load`, `review.candidates`, `evaluation.notes` | A song that is processed to the end and never ready; left-out notes offered on the wrong track |
| Which steps a song has | `song.stages_of`, and `STAGES` used directly by `checkpoints.affected` and `evaluation/runs.py` | The harmony step said to be kept although it runs; evaluating a split song rewrites it with one guitar |
| What is left to do | everything after the first changed step | 11 steps and 120 s announced for 5 steps and 2 s |
| Which recording a part is heard on | three pages and the parts step | Lead and rhythm sound the same in the question about them |
| Which models a song uses | asked of Hugging Face at every read; forced by the studio's worker | Offline, finished songs show as unfinished; a song made with `--fallback` is transcribed again |

The fingerprint of a step decides whether 20 minutes of work are kept, so no step may get another one.

## Goals / Non-Goals

**Goals:** one owner for each of these facts; a disagreement between server and pages fails a test; saved songs untouched.

**Non-Goals:** changing `make run`'s return to the most accurate mode, which is documented and wanted; typing the names of stem files inside the stages; renaming parts without transcribing again, which would change every fingerprint; the queue and the time estimates, which `add-remote-studio` replaces.

## Decisions

**`Pipeline.steps()` is the only reading of a song's state.** It walks the stages as `run` does. A fingerprint depends on the fingerprints of the needed steps, not on their results, so it is known also for steps that come after one still to run; only a step that reads an unanswered question is unknown before that question is asked. `Pipeline.ahead(auto)` derives what the next run does and where it stops. `consequences` compares two such walks, one with the new answer, so `checkpoints.affected` goes away. Alternative: keep `affected` and give it the song's stages. It would still guess what runs instead of comparing fingerprints.

**`Stage.answer(stored, proposal)` is the only rule for the answer in force.** `run`, `steps` and `checkpoints.load` use it, and the readers of `decisions.json` outside the pipeline use `checkpoints.load`.

**A new `settings.py` owns `settings.json`.** A frozen dataclass with the defaults, `load`, and one `configure` that checks and saves. The server saves the choices when a run is asked for, and the worker takes only the song. `decides alone` becomes one of these choices, because it is a property of the song that later runs need. A finished song with unconfirmed questions was made that way even if its file does not say so, so saving an answer for such a song records it.

**The models are settled when a run starts** (`song.to_run`) and saved. Reading uses what is saved, or MuScriptor for songs made before this. If nothing is left that needs them, they are not asked about.

**The server says on which recording each part is heard** (`stems.heard_on`): a part's own track only when the lineup's guitars are exactly the parts of the split, the condition under which their notes were divided by that split.

**Generated types.** `python -m music_maker.studio.contract` writes `web/src/contract.ts` with the lists of names (as `const` arrays, from which `api.ts` derives its types) and answers of the real server for a song in each state, each followed by `satisfies` its type. A Python test fails when the file is not what the server gives now; `vue-tsc`, now part of `npm test`, fails when `api.ts` does not match it. Alternative: types from FastAPI's OpenAPI. The answers are plain dictionaries, so every one would need a model first; that can follow without changing this check.

**Jobs are known by the song's folder**, not by its name, because two people will have songs of the same name.

## Risks / Trade-offs

- [A fingerprint changes by accident] → `tests/test_fingerprints.py` holds those of `main` for seven combinations of options, and the state of the owner's real songs is compared before and after.
- [A song made with the simpler models because MuScriptor was not reachable shows as unfinished once] → the next run settles and saves the models; this was already so whenever the connection came back.
- [Examples in `contract.ts` change often] → they are written by one command, and times, sizes and identifiers are replaced by fixed values.
