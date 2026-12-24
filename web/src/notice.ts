/** Tells through the system that a song needs an answer or is ready, while its page is open behind others. */
import { ref } from "vue";
import type { Song } from "./api.ts";
import { go, songHref, stepFor } from "./common.ts";

const can = "Notification" in window && window.isSecureContext;
/** "ask" while the browser would ask; "off" where it cannot be done or was refused. */
export const notices = ref<"ask" | "on" | "off">(!can ? "off" : state(Notification.permission));

function state(permission: NotificationPermission): "ask" | "on" | "off" {
    return { default: "ask", granted: "on", denied: "off" }[permission] as "ask" | "on" | "off";
}

export async function askToTell(): Promise<void> {
    notices.value = state(await Notification.requestPermission());
}

/** The songs seen at work, on whichever page. */
const working = new Set<string>();

const WORDS: Record<string, (song: Song) => string> = {
    waiting: (song) => `A question waits for you: the ${song.waiting}.`,
    finished: () => "The tab is ready.",
    failed: () => "The run stopped with an error.",
};

export function tellAbout(song: Song): void {
    const now = song.job?.state;
    if (now === "queued" || now === "running") {
        working.add(song.id);
        return;
    }
    if (!working.delete(song.id) || !now || !(now in WORDS) || notices.value !== "on" || !document.hidden) {
        return;
    }
    const notice = new Notification(song.title, { body: WORDS[now](song), tag: song.id });
    notice.onclick = () => {
        window.focus();
        go(songHref(song.id, stepFor(song)));
        notice.close();
    };
}
