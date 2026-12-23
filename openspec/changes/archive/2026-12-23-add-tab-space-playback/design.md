# Design

## Context

`TabPage.vue` listens for keys on the window. Before handing them to `KeyboardController` it drops Space and Enter when the target is inside a `button` or `a`. The controller separately ignores everything typed in `input`, `textarea`, `select` and editable text, which includes sliders. A browser presses a focused button when Space is released, not when it goes down.

The review studio's requirements (`score-review`) are still in the unarchived `add-review-studio` change, so this behaviour gets its own capability, `tab-playback`, instead of a delta on a spec that does not exist yet.

## Goals / Non-Goals

**Goals:**
- One rule for where Space plays, covering Shift+Space too.

**Non-Goals:**
- Other keys: arrows on a focused slider keep moving the slider, Enter keeps pressing buttons.
- Other pages of the studio.

## Decisions

- **The page stops leaving Space to buttons and links.** It keeps doing so for Enter.
- **The controller treats Space on a range slider as a shortcut**, not as typing. Only Space: were sliders no longer "typing targets" at all, the arrows would move the score cursor instead of the slider.
- **The key release is cancelled too.** When a Space press was used for playback, the page also calls `preventDefault` on the matching `keyup`; some browsers (Firefox) press the button even though the `keydown` was cancelled.
- *Alternative: take the focus off a button after each click.* Rejected: it breaks moving through the controls with the keyboard.

## Risks / Trade-offs

- [Keyboard users can no longer press buttons on this page with Space] → Enter still presses them.
- [The test environment does not press buttons on Space] → the rule is unit tested, and checked by hand in Firefox and Chromium.
