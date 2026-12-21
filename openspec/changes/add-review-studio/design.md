# Design

## Context

The pipeline already stores proposals, decisions, stage state and results as files in `workspace/<song>/`. its-mytabs (Vue 3, alphaTab 1.8.0, MIT) has an editing engine in `frontend/src/editor/` and studio components that do not import its backend. Its `TabEditor.vue` page (1962 lines) is tied to its own storage and server.

## Goals / Non-Goals

**Goals:**
- One implementation of pipeline rules, shared by terminal and studio.
- Reuse tested editing code instead of rewriting it.

**Non-Goals:**
- Keeping the copied code in sync with its-mytabs automatically.
- Several users or parallel GPU jobs.

## Decisions

### Server
FastAPI in the Python package, bound to `127.0.0.1`; FastAPI is already present through MuScriptor. The pipeline runs in a child process, so cancelling a run reliably frees GPU memory. One worker takes jobs from a queue. Progress goes to the browser through server-sent events; state is read from project files, so a reload loses nothing. A separate Deno or Node server was rejected because it would duplicate project logic.

The server checks the `Host` and `Origin` headers, so other websites open in the browser cannot drive it. File access is limited to project ids, never paths from the client.

### Screens
Approved by the user on 2026-12-20, drawn with the real data of the sample song: songs, lineup, rhythm, listening, parts, tab, and the dialog for changing an answer. Canvas: https://claude.ai/artifact/6Y7AvocToZ7MgUM7LCQv6h

- The song appears as one strip (sound, bar numbers, doubtful notes per bar) on every screen, so a place in the song looks the same everywhere.
- The five steps in the header are also the way back to an earlier answer.
- Each instrument has one colour in stems, parts and mixer. Doubtful notes have a dashed ring, never colour alone.
- The colours and typeface come from its-mytabs. Text is in English, like the terminal.

### Frontend
Vue 3, Vite and TypeScript with `npm`. Copied from its-mytabs, with its licence notice and source commit recorded in `web/THIRD_PARTY.md`: `editor/` with its tests, the effect palette and the duration picker.

The mixer, transport, navigator and dialogs are new instead of copied: the approved screens differ from those of its-mytabs, and the originals would bring Tailwind, Reka UI and Bootstrap with them.

The copied engine only edits notes on strings. Voice, winds and drums have none, so its note lookup is extended: on such a staff, the "string" of the cursor is the position of the note in its chord.

An alternative was adding the pipeline to its-mytabs directly. Rejected: that application is moving to browser-only storage on Vercel, while this one needs a local GPU process. Files remain compatible because both use `.gp`.

### Playback
One AudioWorklet mixes every source from the same sample position, so sources cannot drift apart. The worklet reports its position, and the cursor over the score is drawn from it: the start of each bar in the recording and alphaTab's beat positions give the place. alphaTab's own player stays off. Stems stay 16-bit in memory, 27 MB each for a song of 2:36; a source is loaded the first time it is heard.

Slow playback uses WSOLA on the mixed signal inside the same worklet: it keeps the pitch, needs no dependency, and changes nothing at full speed. Stretching each stem on its own was rejected because transients of different stems would separate.

The synthesized tab is rendered per track by alphaTab's audio export and becomes one more source. Every bar gets the tempo that makes it last as long as it does in the recording. Measured over 8 minutes with a changing tempo, every bar started within 1.1 ms of its place; alphaTab's own sync points were up to 0.15 s off. A track is rendered again after an edit, when it is next heard.

Bar 10 of the tab is always heard at the place of bar 10. Inserting or deleting a bar moves what is written after it, not the recording. Repeat signs are not offered in the editor, because they would break this.

### Doubtful notes
Confidence is stored beside the score, keyed by track, bar, position and pitch, because `.gp` has no field for it. Rings are drawn over the score from alphaTab's note bounds, so exported files stay clean. A manually edited note no longer matches its key and counts as accepted. Inserting or deleting a bar moves the keys after it, and undo restores them.

### Versions
Generated scores are immutable. Saving creates `edits/<n>.gp` and `edits/<n>.json` with the score it started from, the sync points and the notes still in doubt. Automatic merging of edits into a regenerated score is not attempted.

## Risks / Trade-offs

- [Playback drift between stems and cursor] -> One clock for all sources, tested with a click track.
- [Copied code diverges from its-mytabs] -> Source commit recorded; its tests are copied too.
- [Browser memory on long songs] -> Load on demand. Measured with a song of 8:20 and 13,603 notes: the tab opens in 2 seconds and the page uses 0.4 GB, or 2.1 GB once every recording and every synthesized part was heard.
- [Regenerating after editing confuses the user] -> Show the consequences before applying and keep both versions.
