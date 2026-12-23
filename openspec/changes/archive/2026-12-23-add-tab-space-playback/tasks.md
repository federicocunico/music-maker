# Tasks

## 1. Keyboard

- [x] 1.1 In `keyboard-controller.ts`, treat Space and Shift+Space on a range slider as shortcuts; verify with a test that they are dispatched and that arrows on a slider and Space in a text field or checkbox are not
- [x] 1.2 In `TabPage.vue`, stop leaving Space to buttons and links, and cancel the key release of a Space used for playback; verify with a test of the page that Space on a button toggles playback without clicking it, that Enter still belongs to the button, and that nothing is taken while a dialog is open
- [x] 1.3 Run the web tests, type check and build; verify all pass

## 2. Browser check

- [x] 2.1 In Firefox and Chromium, press Space and Shift+Space after clicking a mute button, a speed button and a volume slider, and in the version list and an open dialog; verify each scenario of the spec
