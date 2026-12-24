/** The studio server. Every function fails with a message that can be shown.
 * The types say what it answers; contract.test.ts holds real answers against them. */
import type { CHECKPOINTS, JOB_STATES, MODES, OPERATIONS, STEMS, TECHNIQUES, VOICINGS } from "./contract.ts";

export interface Stage {
    name: string;
    title: string;
    done: boolean;
}

export interface Job {
    state: (typeof JOB_STATES)[number];
    stage: string | null;
    fraction: number;
    message: string;
    error: string | null;
    seconds: Record<string, number>;
    device: "cuda" | "cpu" | null;
    /** A model being downloaded; checking: the download is over and its files are being checked. */
    download: Download | null;
}

export interface Download {
    name: string;
    done: number;
    total: number | null;
    checking: boolean;
}

/** The device runs will use, and how many times the length of a song they take. */
export interface Computer {
    device: "cuda" | "cpu";
    lengths: Record<Mode, number>;
}

export type Checkpoint = (typeof CHECKPOINTS)[number];
export type Mode = (typeof MODES)[number];
export type StemId = (typeof STEMS)[number];

export interface Stem {
    id: StemId;
    kind: string;
    name: string;
    /** The stem this one was cut from: lead and rhythm are parts of the guitar. */
    part_of: StemId | null;
    seconds: number;
    active: boolean;
}

export interface Song {
    id: string;
    title: string;
    /** The link the song was added from; null for a song added as a file. */
    url?: string | null;
    duration: number;
    /** Bytes the song and everything made from it take on the disk. */
    size: number;
    mode: Mode;
    /** Whether it is processed without asking. */
    auto: boolean;
    stages: Stage[];
    ready: boolean;
    waiting: Checkpoint | null;
    confirmed: Checkpoint[];
    notes: number | null;
    doubtful: number | null;
    job: Job | null;
    after: string | null;
    secondsLeft: number;
    /** How much of the current run is done, 0 to 1; null when nothing runs. */
    runProgress: number | null;
    stems?: Stem[];
}

export interface Part {
    id: string;
    kind: string;
    name: string;
    tuning?: string | number[];
}

export interface LineupValue {
    parts: Part[];
}

export interface RhythmValue {
    tempo: "constant" | "variable";
    bpm: number;
    beats_per_bar: number;
    first_downbeat: number;
    beats?: number[];
}

export interface Operation {
    op: (typeof OPERATIONS)[number];
    part: string;
    to?: string;
    start?: number;
    end?: number;
    doubtful?: boolean;
}

export interface PartsValue {
    parts: Part[];
    operations: Operation[];
}

export interface Doubt {
    about: string;
    reason: string;
    options?: string[];
    part?: string;
    from?: number;
    to?: number;
    bars?: [number, number];
    notes?: number;
    /** Doubled: the two guitars that may both play these bars. */
    parts?: string[];
    /** Files to listen to, for the terminal. */
    listen?: string[];
}

export interface AnswerView<V> {
    value: V;
    /** Lineup and parts: the stem on which each part is heard. */
    heard?: Record<string, StemId>;
    /** Rhythm: the beats of this answer. */
    beats?: number[];
    /** Parts: the owner of each note under this answer. */
    owners?: (string | null)[];
}

export interface Question<V> extends AnswerView<V> {
    proposal: {
        value: V;
        uncertain: Doubt[];
        /** Parts: the notes of each. */
        counts?: Record<string, number>;
        /** Lineup: recordings with next to nothing in them, also those of single drums. */
        inactive?: string[];
        /** Rhythm: other readings of the same beat. */
        alternatives?: { label: string; value: V }[];
    };
    confirmed: boolean;
    problem: string | null;
    barTimes: number[] | null;
    notes: { on: number; off: number; pitch: number; second: string | null }[] | null;
}

export interface Consequences {
    stages: { name: string; title: string; again: boolean }[];
    again: boolean;
    seconds: number;
    edited: boolean;
}

export interface Kinds {
    /** `stem` mostly holds this kind of instrument. */
    kinds: { id: string; name: string; stem: StemId; program: number }[];
    tunings: { name: string; kind: string; strings: number[] }[];
}

/** A note of the tab that needs a look. The key is track, bar, tick and pitch. */
export interface Mark {
    id: string;
    track: string;
    bar: number;
    tick: number;
    pitch: number;
    confidence: number;
    heard: string[];
}

/** A note that was heard but left out of the tab. */
export interface Candidate extends Mark {
    length: number;
    unplayable: boolean;
}

/** What most repetitions of a bar have here, and this bar does not. */
export interface Suggestion {
    id: string;
    track: string;
    bar: number;
    tick: number;
    length: number;
    pitch: number;
    /** The pitch written now; null when a note is missing. */
    was: number | null;
    support: number;
    of: number;
    bars: number[];
    /** The part where a missing note is written now. Missing in versions saved before. */
    elsewhere?: { track: string; tick: number } | null;
}

export type Technique = (typeof TECHNIQUES)[number];

/** A playing technique heard in the stem, on one note or joining two. */
export interface TechniqueSuggestion {
    id: string;
    track: string;
    technique: Technique;
    /** `place` is the string and fret the technique needs, when the tab has the note elsewhere. */
    notes: { bar: number; tick: number; pitch: number; place: [number, number] | null }[];
    confidence: number;
    /** Semitones of a bend. */
    amount: number;
}

export interface ScoreInfo {
    score: string;
    title: string;
    beatsPerBar: number;
    barTimes: number[];
    passes: number;
    /** `stem` is the one on which the part is heard. */
    tracks: { id: string; kind: string; name: string; percussion: boolean; strings: number[] | null; stem: StemId }[];
    marks: Mark[];
    candidates: Candidate[];
    suggestions: Suggestion[];
    techniques: TechniqueSuggestion[];
    rejected: string[];
}

export interface Version {
    id: string;
    created: string | null;
    open: number | null;
    outdated: boolean;
}

export interface Review {
    marks: Mark[];
    candidates: Candidate[];
    /** Missing in versions saved before suggestions existed. */
    suggestions?: Suggestion[];
    techniques?: TechniqueSuggestion[];
    rejected?: string[];
    barTimes: number[];
    tracks: { id: string; kind: string }[];
    passes: number;
}

export interface ReferenceInfo {
    id: string;
    created: string;
    source: "marked" | "imported" | "dataset";
    label: string;
    bars: [number, number] | null;
    start: number;
    end: number;
    tracks: string[] | null;
    count: number;
}

export interface SyncPoint {
    barIndex: number;
    barPosition: number;
    barOccurence: number;
    millisecondOffset: number;
}

async function call<T>(path: string, method = "GET", body?: unknown): Promise<T> {
    let answer: Response;
    try {
        answer = await fetch(`/api${path}`, {
            method,
            headers: body === undefined ? {} : { "Content-Type": "application/json" },
            body: body === undefined ? undefined : JSON.stringify(body),
        });
    } catch {
        throw new Error("The studio is not running. Start it again with make studio, then reload this page.");
    }
    const data = await answer.json().catch(() => null);
    if (!answer.ok) {
        throw new Error(typeof data?.detail === "string" ? data.detail : "The studio could not do this.");
    }
    return data as T;
}

export type Voicing = (typeof VOICINGS)[number];

/** What to choose for a song. What is left out stays as it is. */
export interface RunOptions {
    mode?: Mode;
    /** Accept every proposal without asking. */
    auto?: boolean;
    leadRhythm?: boolean;
    harmony?: boolean;
    voicing?: Voicing;
}

const at = (song: string) => `/songs/${encodeURIComponent(song)}`;

export const api = {
    songs: () => call<Song[]>("/songs"),
    song: (id: string) => call<Song>(at(id)),
    kinds: () => call<Kinds>("/kinds"),
    computer: () => call<Computer>("/computer"),
    remove: (id: string) => call<unknown>(at(id), "DELETE"),
    run: (id: string, options: RunOptions = {}) =>
        call<Song>(`${at(id)}/run`, "POST", {
            mode: options.mode,
            auto: options.auto,
            lead_rhythm: options.leadRhythm,
            harmony: options.harmony,
            voicing: options.voicing,
        }),
    stop: (id: string) => call<Song>(`${at(id)}/stop`, "POST"),
    audioUrl: (id: string, stem: string) => `/api${at(id)}/audio/${stem}`,
    peaks: (id: string, stem: string, points: number, start = 0, end?: number) =>
        call<number[]>(`${at(id)}/peaks/${stem}?points=${points}&start=${start}${end === undefined ? "" : `&end=${end}`}`),

    question: <V>(id: string, name: Checkpoint) => call<Question<V>>(`${at(id)}/questions/${name}`),
    change: <V>(id: string, name: Checkpoint, value: V, commands: string[] = []) =>
        call<AnswerView<V>>(`${at(id)}/questions/${name}/change`, "POST", { value, commands }),
    consequences: (id: string, name: Checkpoint, value: unknown) =>
        call<Consequences>(`${at(id)}/questions/${name}/consequences`, "POST", { value }),
    answer: (id: string, name: Checkpoint, value: unknown) => call<Song>(`${at(id)}/questions/${name}`, "PUT", { value }),

    score: (id: string) => call<ScoreInfo>(`${at(id)}/score`),
    versions: (id: string) => call<Version[]>(`${at(id)}/versions`),
    version: (id: string, version: string) =>
        call<{ score: string; review: Review } | null>(`${at(id)}/versions/${version}`),
    save: (id: string, body: { gp: string; score: string; sync: SyncPoint[]; review: Review }) =>
        call<{ id: string }>(`${at(id)}/versions`, "POST", body),
    export: (id: string, version: string) =>
        call<{ folder: string; files: string[] }>(`${at(id)}/versions/${version}/export`, "POST"),
    retry: (id: string, body: { first: number; last: number; source: string; kinds: string[] }) =>
        call<{ bar: number; tick: number; length: number; pitch: number }[]>(`${at(id)}/retry`, "POST", body),
    references: (id: string) => call<ReferenceInfo[]>(`${at(id)}/references`),
    markReference: (id: string, body: { gp: string; barTimes: number[]; kinds: string[]; first: number; last: number; tracks: string[] }) =>
        call<ReferenceInfo>(`${at(id)}/references`, "POST", body),
    removeReference: (id: string, reference: string) => call<unknown>(`${at(id)}/references/${reference}`, "DELETE"),
    async importReference(id: string, file: File, firstBar: number): Promise<ReferenceInfo> {
        const answer = await fetch(`/api${at(id)}/references/import?filename=${encodeURIComponent(file.name)}&first_bar=${firstBar}`, {
            method: "POST",
            body: file,
        }).catch(() => null);
        const data = await answer?.json().catch(() => null);
        if (!answer?.ok) {
            throw new Error(typeof data?.detail === "string" ? data.detail : "The tab could not be imported.");
        }
        return data as ReferenceInfo;
    },
    exportUrl: (id: string, file: string) => `/api${at(id)}/exports/${encodeURIComponent(file)}`,

    async tab(id: string, version: string): Promise<Uint8Array> {
        const answer = await fetch(`/api${at(id)}/versions/${version}/file`);
        if (!answer.ok) {
            throw new Error("This version could not be opened.");
        }
        return new Uint8Array(await answer.arrayBuffer());
    },

    /** A song from a YouTube link. ``progress`` goes from 0 to 1 while its audio is downloaded. */
    async link(url: string, progress: (fraction: number) => void): Promise<Song> {
        const lost = "The studio is not running. Start it again with make studio.";
        const failed = "The link could not be added.";
        const answer = await fetch("/api/links", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ url }),
        }).catch(() => null);
        if (!answer) {
            throw new Error(lost);
        }
        if (!answer.ok || !answer.body) {
            const data = await answer.json().catch(() => null);
            throw new Error(typeof data?.detail === "string" ? data.detail : failed);
        }
        // One JSON object on each line; a part that arrives may end inside a line.
        const reader = answer.body.pipeThrough(new TextDecoderStream()).getReader();
        let rest = "";
        for (;;) {
            const part = await reader.read().catch(() => null);
            if (!part || part.done) {
                throw new Error(lost);
            }
            const lines = (rest + part.value).split("\n");
            rest = lines.pop()!;
            for (const line of lines) {
                const data = JSON.parse(line);
                if (data.song) {
                    return data.song as Song;
                }
                if (data.detail !== undefined) {
                    throw new Error(data.detail);
                }
                progress(data.fraction);
            }
        }
    },

    /** Has the file made and answers where to fetch it. Aborting ``signal`` stops the work. */
    async prepareDownload(
        id: string,
        kind: "mix" | "tracks",
        stems: string[],
        progress: (fraction: number) => void,
        signal: AbortSignal,
    ): Promise<string> {
        const lost = "The studio is not running. Start it again with make studio.";
        const answer = await fetch(`/api${at(id)}/downloads`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ kind, stems }),
            signal,
        }).catch(() => null);
        if (!answer) {
            throw new Error(lost);
        }
        if (!answer.ok || !answer.body) {
            const data = await answer.json().catch(() => null);
            throw new Error(typeof data?.detail === "string" ? data.detail : "The file could not be made.");
        }
        // One JSON object on each line; a part that arrives may end inside a line.
        const reader = answer.body.pipeThrough(new TextDecoderStream()).getReader();
        let rest = "";
        for (;;) {
            const part = await reader.read().catch(() => null);
            if (!part || part.done) {
                throw new Error(lost);
            }
            const lines = (rest + part.value).split("\n");
            rest = lines.pop()!;
            for (const line of lines) {
                const data = JSON.parse(line);
                if (data.file) {
                    return data.file as string;
                }
                if (data.detail !== undefined) {
                    throw new Error(data.detail);
                }
                progress(data.fraction);
            }
        }
    },

    /** ``progress`` goes from 0 to 1 while the file is sent. */
    upload(file: File, progress: (fraction: number) => void): Promise<Song> {
        return new Promise((resolve, reject) => {
            const request = new XMLHttpRequest();
            request.open("POST", `/api/songs?filename=${encodeURIComponent(file.name)}`);
            request.upload.onprogress = (e) => progress(e.loaded / e.total);
            request.onerror = () => reject(new Error("The studio is not running. Start it again with make studio."));
            request.onload = () => {
                const data = JSON.parse(request.responseText || "null");
                if (request.status === 200) {
                    resolve(data);
                } else {
                    reject(new Error(data?.detail ?? "The file could not be added."));
                }
            };
            request.send(file);
        });
    },
};

/** Calls back with the songs that changed, and after a lost connection returns. */
export function watch(changed: (songs: string[] | "all") => void): () => void {
    const events = new EventSource("/api/events");
    let lost = false;
    events.onmessage = (e) => changed(JSON.parse(e.data));
    events.onerror = () => (lost = true);
    events.onopen = () => {
        if (lost) {
            lost = false;
            changed("all");
        }
    };
    return () => events.close();
}
