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

### Frontend
Vue 3, Vite and TypeScript with `npm`. Copied from its-mytabs with its licence notice and source commit recorded in `web/THIRD_PARTY.md`:
- `editor/` with its tests, `studio/score-nav.ts`;
- `MixerPanel`, `TrackNavigator`, `TransportBar`, `EditorSidebar`, the editor dialogs and the `ui/` components they use.

The page itself is new. Its Deno-specific Vite configuration is not copied.

An alternative was adding the pipeline to its-mytabs directly. Rejected: that application is moving to browser-only storage on Vercel, while this one needs a local GPU process. Files remain compatible because both use `.gp`.

### Playback
Web Audio is the master clock. Stems are decoded once and started at the same context time, and alphaTab follows through its external-media player mode. The synthesized tab is rendered to audio per track and treated as another source, so everything shares one clock. Slow playback uses a pitch-preserving stretch in an AudioWorklet; the first task group tests this because it is the least certain part.

Six stems of a 2:35 song take roughly 330 MB decoded. Drum pieces and vocal splits load only when soloed, and long songs stream instead.

### Doubtful notes
Confidence is stored beside the score, keyed by track, position and pitch, because `.gp` has no field for it. alphaTab note styles draw doubtful notes with a colour and a different note head. A manually edited note counts as accepted.

### Versions
Generated scores are immutable. Saving creates `edits/<n>.gp` with a reference to the generated score it started from. Automatic merging of edits into a regenerated score is not attempted.

## Risks / Trade-offs

- [Playback drift between stems and cursor] -> One clock for all sources, tested with a click track.
- [Copied code diverges from its-mytabs] -> Source commit recorded; its tests are copied too.
- [Browser memory on long songs] -> Load on demand, with a tested limit.
- [Regenerating after editing confuses the user] -> Show the consequences before applying and keep both versions.
