import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { createApp, h, nextTick, ref } from "vue";
import ModalDialog from "./ModalDialog.vue";

const shown = vi.fn(function (this: HTMLDialogElement) {
    this.open = true;
});
beforeEach(() => {
    shown.mockClear();
    HTMLDialogElement.prototype.showModal = shown;
});
afterEach(() => (document.body.innerHTML = ""));

/** What a browser does at the second Escape, without asking. */
async function force() {
    const dialog = document.querySelector("dialog")!;
    dialog.open = false;
    dialog.dispatchEvent(new Event("close"));
    await nextTick();
    await nextTick();
}

test("a dialog that must stay is opened again, one that may close is gone", async () => {
    const open = ref(true);
    let stays = true;
    const close = () => (open.value = stays);
    const app = createApp({ render: () => (open.value ? h(ModalDialog, { title: "Sign in", onClose: close }) : null) });
    app.mount(document.body.appendChild(document.createElement("div")));
    expect(shown).toHaveBeenCalledTimes(1);
    await force();
    expect(shown).toHaveBeenCalledTimes(2);
    stays = false;
    await force();
    expect(shown).toHaveBeenCalledTimes(2);
    expect(document.querySelector("dialog")).toBeNull();
    app.unmount();
});
