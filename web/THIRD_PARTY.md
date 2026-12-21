# Third-party code

## its-mytabs

`src/editor/` comes from [its-mytabs](https://github.com/louislam/its-mytabs), from the fork used for this project at commit `7c8b14e9ac8ad22a67900f6ec989f06d6ccfdc75` (`frontend/src/editor/`), with its tests. `src/tab/EditPanel.vue` and `src/tab/TabDialogs.vue` follow its `EditorSidebar.vue`, `DurationPicker.vue`, `BarSettingsDialog.vue`, `BendDialog.vue` and `TrackManagerDialog.vue`.

Changes made here are marked "Studio change" in the files:

- `EditorController.ts`: `transact` is public; `annotate`, `side` and `onEdited` let doubtful notes be undone together with the score.
- `history.ts`: snapshots can carry that data, and steps that leave the score as it is share one copy of it.
- `EditorCursor.ts`, `validation.ts`: parts without strings can be edited too.
- `keymap.ts`: keys for doubtful notes; Tab leaves the score.
- `mutations/structure.ts`: tracks without strings can be added.
- `mutations/beat.ts`, `mutations/effects.ts`, `mutations/structure.ts`: cleared texts are `null`, as alphaTab 1.8.0 types them.

`persistence.ts` and `phase0-spike.test.ts` were not copied.

```
MIT License

Copyright (c) 2025 Louis Lam

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Packages

Installed by npm and included in the built pages, each under its own licence: alphaTab (MPL-2.0) with the Bravura font (SIL OFL 1.1) and the SONiVOX sound bank (Apache-2.0), Vue (MIT), and IBM Plex from Fontsource (SIL OFL 1.1).
