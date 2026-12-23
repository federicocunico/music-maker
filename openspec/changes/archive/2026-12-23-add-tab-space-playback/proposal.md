# Proposal

## Why

On the Tab page, Space plays and pauses the song, except when a button has the focus: then it presses that button again. After any click in the mixer or the transport, the next Space therefore mutes a part or changes the speed instead of stopping the sound.

## What Changes

- Space and Shift+Space play/pause (from the cursor, from the start of the bar) when a button, a link or a slider (volume, position in the song) has the focus on the Tab page.
- Space no longer presses the focused button on this page. Enter still does.
- Unchanged: number fields, lists, checkboxes and open dialogs keep their own use of Space; other pages are not affected.

## Capabilities

### New Capabilities
- `tab-playback`: how the finished tab is played from the keyboard.

### Modified Capabilities

## Impact

`web/src/pages/TabPage.vue`, `web/src/editor/keyboard-controller.ts` and their tests. No server, API or dependency changes.
