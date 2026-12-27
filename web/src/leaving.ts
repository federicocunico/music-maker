/** Asks before a page is left with changes that would be lost: by a link, by the browser, or for anything else on it. */
import { onBeforeUnmount, shallowRef } from "vue";
import { go, guard } from "./common.ts";

export function useLeaving(unsaved: () => boolean) {
    /** What the user wants to do instead, while the question is open. */
    const leaving = shallowRef<(() => void) | null>(null);

    /** Do something that drops the changes, after asking when there are any. */
    function ask(next: () => void) {
        if (unsaved()) {
            leaving.value = next;
        } else {
            next();
        }
    }
    function leave() {
        const next = leaving.value;
        leaving.value = null;
        next?.();
    }

    const mayLeave = () => {
        if (!unsaved()) {
            return true;
        }
        const wanted = location.hash;
        leaving.value = () => {
            guard.leave = null;
            go(wanted);
        };
        return false;
    };
    guard.leave = mayLeave;
    guard.unsaved = unsaved;
    const warn = (e: BeforeUnloadEvent) => unsaved() && e.preventDefault();
    window.addEventListener("beforeunload", warn);
    // Before the next page is made, which may ask for itself.
    onBeforeUnmount(() => {
        guard.leave = null;
        guard.unsaved = () => false;
        window.removeEventListener("beforeunload", warn);
    });
    return { leaving, ask, leave };
}
