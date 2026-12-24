/** Who is using the page, and at which door of the server. Known once the server has answered. */
import { ref } from "vue";

export interface Me {
    /** False for `make studio`, which one person uses on this computer. */
    server: boolean;
    /** Through the door for people elsewhere, who sign in. */
    remote: boolean;
    /** Null for someone not signed in. */
    name: string | null;
    admin: boolean;
}

export const me = ref<Me>({ server: false, remote: false, name: null, admin: false });

/** Why nothing answers, and what to do about it. */
export function lost(): string {
    if (me.value.remote) {
        return "The server does not answer. Check your connection; if it goes on, ask the admin.";
    }
    return `The studio is not running. Start it again with ${me.value.server ? "make server" : "make studio"}, then reload this page.`;
}
