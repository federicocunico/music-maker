/** Small things every screen uses: colours, times, and the address of a screen. */
import { ref } from "vue";
import type { Checkpoint, Download, Engine, Song, Waits } from "./api.ts";

const COLORS: Record<string, string> = {
    guitar: "#f08a5d",
    bass: "#6fb1ee",
    drums: "#c3ccd6",
    voice: "#f2a3c4",
    backing_voice: "#ab98ee",
    winds: "#56c7ac",
    trumpet: "#56c7ac",
    trombone: "#8fcf7a",
    sax: "#56c7ac",
    other: "#56c7ac",
    piano: "#8fa0b3",
    organ: "#d9b36c",
    synth: "#7fd1de",
    strings: "#d58fd8",
};
/** Bytes as base64, in pieces small enough for the browser. */
export function base64(bytes: Uint8Array): string {
    let text = "";
    for (let i = 0; i < bytes.length; i += 0x8000) {
        text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    }
    return btoa(text);
}

export const colorOf = (kind: string): string => COLORS[kind] ?? "#8fa0b3";

/** The models that transcribe a song, as the user knows them. */
export const MODELS: Record<Engine, string> = {
    muscriptor: "MuScriptor large",
    "muscriptor-medium": "MuScriptor medium, the lighter model",
    fallback: "the simpler models, which know only guitar, bass, piano and drums",
};

export function clock(seconds: number): string {
    const whole = Math.max(0, Math.floor(seconds));
    return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

export function roughly(seconds: number): string {
    if (seconds < 50) {
        return "less than a minute";
    }
    const minutes = Math.round(seconds / 60);
    if (minutes >= 90) {
        return `about ${Math.round(minutes / 30) / 2} hours`;
    }
    return minutes === 1 ? "about 1 minute" : `about ${minutes} minutes`;
}

/** Memory is counted in units of 2^30 bytes. */
export const MEMORY = 2 ** 30;

/** What a queued run waits for. */
export function waitsFor(waits: Waits | null, before = 0, after: string | null = null): string {
    if (waits?.for === "memory") {
        const gb = (bytes: number) => Math.round(bytes / MEMORY);
        const until = waits.ours ? " until a run ends" : "";
        return `Waiting for graphics memory${until}: ${gb(waits.free)} GB free, ${gb(waits.needed)} GB needed`;
    }
    if (waits?.for === "paused") {
        return "Waiting: the queue is paused";
    }
    if (after) {
        return `Waiting for ${after} to finish`;
    }
    return before ? `Waiting for its turn, ${count(before, "run")} ahead` : "Waiting for its turn";
}

/** When a run starts and is ready, by the clock; empty when nothing is queued or running. */
export function timesOf(song: Song): string {
    if (song.endsAt === null || song.startsAt === null) {
        return "";
    }
    const at = (seconds: number) => {
        const when = new Date(1000 * seconds);
        const time = when.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
        return when.toDateString() === new Date().toDateString() ? time : `${time} on ${when.toLocaleDateString([], { weekday: "long" })}`;
    };
    const end = `${song.stopsAt ? "asks you" : "is ready"} at about ${at(song.endsAt)}`;
    const text = song.job?.state === "queued" ? `Starts at about ${at(song.startsAt)} and ${end}` : `The song ${end}`;
    const waits = song.job?.waits;
    if (waits?.for === "memory" && !waits.ours) {
        return `${text}, if that memory is freed soon`;
    }
    return waits?.for === "paused" ? `${text}, if the queue goes on soon` : text;
}

/** What the download bar says: its label, how far it is (null when unknown) and the sizes. */
export function downloadState(d: Download): { label: string; value: number | null; note: string } {
    const gb = (bytes: number) => (bytes / 1e9).toFixed(bytes < 1e9 ? 2 : 1);
    if (d.checking) {
        return { label: `Checking ${d.name}`, value: null, note: "" };
    }
    return {
        label: `Downloading ${d.name}, needed only the first time`,
        value: d.total ? d.done / d.total : null,
        note: d.total ? `${gb(d.done)} of ${gb(d.total)} GB` : `${gb(d.done)} GB`,
    };
}

export function count(n: number, one: string, many = `${one}s`): string {
    return `${n} ${n === 1 ? one : many}`;
}

/** Bytes, as disks are sold, or with ``one`` 2^30, as memory is; MB below one GB. */
export function gigabytes(bytes: number, one = 1e9): string {
    const gb = bytes / one;
    return gb >= 1 ? `${gb >= 100 ? Math.round(gb) : gb.toFixed(1)} GB` : bytes ? `${Math.max(1, Math.round(bytes / 1e6))} MB` : "0 MB";
}

/** Seconds since 1970, by the clock; with the day when it is not today. */
export function moment(seconds: number): string {
    const when = new Date(1000 * seconds);
    const time = when.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    return when.toDateString() === new Date().toDateString() ? time : `${when.toLocaleDateString([], { day: "numeric", month: "short" })}, ${time}`;
}

const NAMES = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"];
export const pitchName = (pitch: number): string => NAMES[pitch % 12];
/** Open strings by their names, from the lowest: "D A D G A D". */
export const stringNames = (strings: number[]): string => strings.map(pitchName).join(" ");

// --- address ---

export type Step = Checkpoint | "listen" | "tab";
export interface Route {
    page: "songs" | "song" | "account" | "admin" | "invite";
    song: string | null;
    step: Step | null;
    /** Of an invitation. It comes after the #, which is never sent, so no log holds it. */
    secret: string | null;
}

function read(): Route {
    const [, kind, name, step] = location.hash.split("/");
    const nothing = { song: null, step: null, secret: null };
    if (kind === "song" && name) {
        return { ...nothing, page: "song", song: decodeURIComponent(name), step: (step as Step) || null };
    }
    if (kind === "invite" && name) {
        return { ...nothing, page: "invite", secret: name };
    }
    return { ...nothing, page: kind === "account" || kind === "admin" ? kind : "songs" };
}

export const route = ref<Route>(read());
/** `leave` says whether the page may be left; `unsaved`, whether something would be lost. */
export const guard = { leave: null as (() => boolean) | null, unsaved: () => false };

let current = location.hash;
window.addEventListener("hashchange", () => {
    const next = read();
    const { page, song, step } = route.value;
    if (guard.leave && (next.page !== page || next.song !== song || next.step !== step) && !guard.leave()) {
        history.replaceState(null, "", current || "#/");
        return;
    }
    current = location.hash;
    route.value = next;
});

export const songHref = (song: string, step?: Step): string => `#/song/${encodeURIComponent(song)}${step ? `/${step}` : ""}`;
export function go(href: string): void {
    location.hash = href;
}

/** The name of a tuning, for a list of those of one instrument. */
export const tuningName = (name: string): string => name.replace(/^(guitar|bass)-/, "").replaceAll("-", " ");

/** The screen that matters now for a song. */
export function stepFor(song: Song): Step {
    if (song.job?.active) {
        return "listen";
    }
    return song.waiting ?? (song.ready ? "tab" : "listen");
}

/** The stage that proposes the answer of a question: of the same name, but for the tracks of a sheet. */
export const stageOf = (question: string): string => (question === "tracks" ? "staves" : question);

/** A question can be opened once its stage has proposed an answer. */
export function reached(song: Song, step: Step): boolean {
    if (step === "listen") {
        return true;
    }
    return step === "tab" ? song.ready : song.stages.some((s) => s.name === stageOf(step) && s.done);
}

/** A split instrument once: its parts when more than one is there, else the whole. */
export function once<T extends { id: string; part_of: string | null }>(stems: T[]): T[] {
    const parts = (id: string) => stems.filter((s) => s.part_of === id).length;
    return stems.filter((s) => (s.part_of ? parts(s.part_of) > 1 : parts(s.id) < 2));
}
