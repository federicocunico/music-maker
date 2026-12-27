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
    /** How to start the studio again when it is closed, such as "with make studio"; null for people elsewhere, who cannot. */
    again: string | null;
}

export const me = ref<Me>({ server: false, remote: false, name: null, admin: false, again: "with make studio" });

/** The command that says what is wrong with this computer, for those who started the studio with one. */
export function doctor(): string | null {
    const again = me.value.again;
    return again?.startsWith("with make") ? `make ${again.includes("docker-") ? "docker-" : ""}doctor` : null;
}

/** Why nothing answers, and what to do about it. */
export function lost(): string {
    if (me.value.remote) {
        return "The server does not answer. Check your connection; if it goes on, ask the admin.";
    }
    return `The studio is not running. Start it again ${me.value.again}, then reload this page.`;
}
