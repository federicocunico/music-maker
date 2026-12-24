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

/** The tabs of one browser tell each other which songs someone has just seen stop, and when. */
const tabs = "BroadcastChannel" in window ? new BroadcastChannel("music-maker-seen") : null;
const seen = new Map<string, number>();
tabs?.addEventListener("message", (e) => seen.set(e.data, Date.now()));
/** Milliseconds within which every tab has heard of it. */
const TOGETHER = 1000;

const WORDS: Record<string, (song: Song) => string> = {
    waiting: (song) => `A question waits for you: the ${song.waiting}.`,
    finished: () => "The tab is ready.",
    failed: () => "The run stopped with an error.",
};

export function tellAbout(song: Song): void {
    const now = song.job?.state;
    if (song.job?.active) {
        working.add(song.id);
        return;
    }
    if (!working.delete(song.id) || !now || !(now in WORDS)) {
        return;
    }
    if (!document.hidden) {
        tabs?.postMessage(song.id);
    } else if (notices.value === "on") {
        const since = Date.now() - TOGETHER;
        setTimeout(() => (seen.get(song.id) ?? 0) < since && show(song, WORDS[now](song)), TOGETHER);
    }
}

function show(song: Song, body: string): void {
    let notice: Notification;
    try {
        notice = new Notification(song.title, { body, tag: song.id });
    } catch {
        notices.value = "off"; // Chrome on Android asks for the permission, then makes none for a page
        return;
    }
    notice.onclick = () => {
        window.focus();
        go(songHref(song.id, stepFor(song)));
        notice.close();
    };
}
