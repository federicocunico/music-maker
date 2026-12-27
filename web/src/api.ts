/** The studio server. Every function fails with a message that can be shown.
 * The types say what it answers; contract.examples.ts holds real answers against them. */
import type {
    CHECKPOINTS,
    ENGINES,
    JOB_STATES,
    MODES,
    OPERATIONS,
    SHEET_CHECKPOINTS,
    STEMS,
    TECHNIQUES,
    VOICINGS,
} from "./contract.ts";
import { lost, type Me, me } from "./who.ts";

export type { Me } from "./who.ts";

export interface Stage {
    name: string;
    title: string;
    done: boolean;
}

/** Why a queued job does not start yet; the memory is in bytes, and `ours` when a run of the server has it. */
export type Waits = { for: "place" | "paused" } | { for: "memory"; free: number; needed: number; ours: boolean };

export interface Job {
    state: (typeof JOB_STATES)[number];
    /** Queued or running. */
    active: boolean;
    waits: Waits | null;
    stage: string | null;
    fraction: number;
    message: string;
    error: string | null;
    seconds: Record<string, number>;
    device: Device | null;
    /** A model being downloaded; checking: the download is over and its files are being checked. */
    download: Download | null;
}

export interface Download {
    name: string;
    done: number;
    total: number | null;
    checking: boolean;
}

/** An NVIDIA card, the graphics of a Mac, or the processor. */
export type Device = "cuda" | "mps" | "cpu";

/** The device runs will use, and how many times the length of a song they take. */
export interface Computer {
    device: Device;
    lengths: Record<Mode, number>;
    /** The same with the lighter main model. */
    lighter: Record<Mode, number>;
    /** The most accurate model that fits in this computer, and why; null when its memory is not known. */
    suggested: { model: Engine; why: string } | null;
}

/** The questions of a recording, then the one of a sheet. */
export type Checkpoint = (typeof CHECKPOINTS)[number] | (typeof SHEET_CHECKPOINTS)[number];
export type Mode = (typeof MODES)[number];
/** The models that transcribe a song. */
export type Engine = (typeof ENGINES)[number];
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

export type Song = SoundSong | SheetSong;

/** A song made from a recording. */
export interface SoundSong extends AnySong {
    source: "sound";
    pages: null;
    pictures: number;
    /** Seconds. */
    duration: number;
}

/** A song made from a sheet. It has no stems, audio, peaks, downloads, retry or references: those
 * addresses refuse it. Its ``mode`` and ``model`` mean nothing. */
export interface SheetSong extends AnySong {
    source: "sheet";
    pages: number;
    /** How many of the pages are pictures, and so read from their pixels. */
    pictures: number;
    /** Seconds; null until its bars are read. */
    duration: number | null;
}

interface AnySong {
    id: string;
    title: string;
    /** The link the song was added from; null for a song added as a file. */
    url?: string | null;
    /** Bytes the song and everything made from it take on the disk. */
    size: number;
    mode: Mode;
    model: Engine;
    /** Whether it is processed without asking. */
    auto: boolean;
    stages: Stage[];
    ready: boolean;
    waiting: Checkpoint | null;
    confirmed: Checkpoint[];
    notes: number | null;
    doubtful: number | null;
    job: Job | null;
    /** The song it waits for, when it is one of the same user, and how many runs are ahead of it. */
    after: string | null;
    before: number;
    /** When the run is expected to start, and to be ready or, with ``stopsAt``, to come to that
     * question; seconds since 1970. */
    startsAt: number | null;
    endsAt: number | null;
    stopsAt: Checkpoint | null;
    secondsLeft: number;
    /** How much of the current run is done, 0 to 1; null when nothing runs. */
    runProgress: number | null;
    stems?: Stem[];
    /** Files of the tabs exported so far. */
    exports?: string[];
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

/** A track of a sheet, as proposed and as answered. */
export interface SheetTrack {
    id: string;
    name: string;
    kind: string;
    /** At most two staves of notes and one tab. A staff in no track is left out. */
    staves: string[];
    /** Open strings from the lowest; null for drums and for what has no strings. */
    strings: number[] | null;
    capo: number;
}

export interface TracksValue {
    /** Quarter notes a minute. */
    tempo: number;
    tracks: SheetTrack[];
}

/** What is not printed on a sheet, and what was taken for it. */
export interface Assumed {
    what: string;
    track: string | null;
    text: string;
}

/** The question about the tracks of a sheet. Heights are in points from the top of the page, as
 * ``sheetUrl`` takes them. */
export interface TracksQuestion {
    value: TracksValue;
    proposal: {
        value: TracksValue;
        staves: { id: string; kind: "staff" | "tab" | "drums"; strings: number | null }[];
        assumed: Assumed[];
        /** The first system with all tracks, and where each staff is in it. */
        picture: { page: number; top: number; bottom: number; staves: Record<string, [number, number]> };
        /** Systems whose staves are a guess. */
        unsure: number[];
    };
    confirmed: boolean;
    problem: string | null;
    /** Where those systems are, and which bars they hold, from 0. */
    systems: { page: number; top: number; bottom: number; first: number; bars: number }[];
    barTimes: null;
    notes: null;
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
    /** again: not kept; asks: its question may be asked again, if the answer no longer fits. */
    stages: { name: string; title: string; again: boolean; asks: boolean }[];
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

/** A place of a sheet that was not clear. */
export interface SheetDoubt {
    id: string;
    track: string | null;
    bar: number;
    /** Null when the whole bar is meant. */
    tick: number | null;
    reason: "length" | "disagree" | "sign" | "drum" | "estimated" | "staves" | "string" | "page" | "bars";
    text: string;
}

/** Where a bar is printed, in points from the top left of its page. */
export interface Place {
    page: number;
    /** Those of the whole system, with what is written around its staves. */
    top: number;
    bottom: number;
    x0: number;
    x1: number;
    /** The number of the bar on the sheet. */
    number: number;
    /** Where each track is in it: the first and the last line of its staves. A hidden one is missing. */
    tracks: Record<string, [number, number]>;
}

/** The tab of a sheet. What comes from hearing is there and empty. */
export interface SheetScoreInfo {
    source: "sheet";
    score: string;
    title: string;
    /** Quarter notes in the first bar. */
    beatsPerBar: number;
    /** From the tempo and the times, every bar once: repeats are not played. */
    barTimes: number[];
    /** The time signature of each bar. */
    times: [number, number][];
    passes: number;
    tracks: { id: string; kind: string; name: string; percussion: boolean; strings: number[] | null; stem: null }[];
    marks: Mark[];
    candidates: Candidate[];
    suggestions: Suggestion[];
    techniques: TechniqueSuggestion[];
    rejected: string[];
    doubts: SheetDoubt[];
    /** Whether the sheet repeats bars, which Guitar Pro plays and the studio does not. */
    repeats: boolean;
    assumed: Assumed[];
    /** The size of each page in points. */
    pages: { width: number; height: number }[];
    /** Each bar. */
    places: Place[];
}

export interface ScoreInfo {
    source: "sound";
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
    /** Those still open, for a sheet: one that was accepted, or whose bar was changed, is left out.
     * Only a sheet has this. */
    doubts?: SheetDoubt[];
    /** For a sheet: the printed bar, from 0, that each bar of the tab was read from; null for one that
     * was added. Missing until a version is saved: then they are the same. */
    printed?: (number | null)[];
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
        throw new Error(lost());
    }
    const data = await answer.json().catch(() => null);
    if (answer.status === 401) {
        me.value = { ...me.value, name: null, admin: false }; // the session is over: App.vue asks to sign in
    }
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
    /** The lighter main model instead of the large one. */
    lighter?: boolean;
}

const at = (song: string) => `/songs/${encodeURIComponent(song)}`;

/** A note heard in bars transcribed again; ticks as alphaTab counts them. */
export interface NewNote {
    bar: number;
    tick: number;
    length: number;
    pitch: number;
}

/** Work the server reports on while it goes: one JSON object on each line, the last with the
 * result or with ``detail``, why there is none. An empty line only keeps the connection open. */
async function inLines<T extends object>(
    path: string,
    body: unknown,
    failed: string,
    told: (line: any) => void,
    signal?: AbortSignal,
): Promise<T> {
    const answer = await fetch(`/api${path}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal,
    }).catch(() => null);
    if (!answer) {
        throw new Error(lost());
    }
    if (!answer.ok || !answer.body) {
        const data = await answer.json().catch(() => null);
        throw new Error(typeof data?.detail === "string" ? data.detail : failed);
    }
    const reader = answer.body.pipeThrough(new TextDecoderStream()).getReader();
    let rest = "";
    for (;;) {
        const part = await reader.read().catch(() => null);
        if (!part || part.done) {
            throw new Error(lost());
        }
        const lines = (rest + part.value).split("\n");
        rest = lines.pop()!; // a part that arrives may end inside a line
        for (const line of lines.filter(Boolean)) {
            const data = JSON.parse(line);
            if (data.detail !== undefined) {
                throw new Error(data.detail);
            }
            if (data.fraction === undefined) {
                return data as T;
            }
            told(data);
        }
    }
}

// --- what the admin sees ---

export interface AdminState {
    card: { name: string; total: number; used: number; busy: number } | null;
    memory: { used: number; total: number };
    processor: number;
    /** Runs at once, and the numbers that may be chosen. */
    places: number;
    choices: number[];
    paused: boolean;
    queue: QueuedRun[];
}

export interface QueuedRun {
    number: number;
    user: string;
    song: string;
    title: string;
    bars: [number, number] | null;
    job: Job;
    /** What it does now, in words. */
    step: string | null;
    startsAt: number;
    endsAt: number;
}

export interface People {
    disk: { free: number; total: number; floor: number };
    models: number;
    address: string | null;
    /** Whether the admin's password is long enough to be used from elsewhere. */
    adminFromElsewhere: boolean;
    people: Person[];
}

export interface Person {
    name: string;
    disabled: boolean;
    /** Has a password. */
    active: boolean;
    /** Times are seconds since 1970. */
    made: number;
    seen: number | null;
    /** Until when the invitation works. */
    invited: number | null;
    /** Bytes the songs may take. */
    space: number;
    size: number;
    /** Whether the songs take all they may. */
    over: boolean;
    results: number;
    songs: PersonSong[];
}

export interface PersonSong {
    id: string;
    title: string;
    size: number;
    /** Of which intermediate results. */
    results: number;
    changed: number;
    failed: boolean;
    /** Whether the last run wrote anything to read. */
    log: boolean;
    busy: boolean;
}

export interface Invited {
    /** Null while the server has no address. */
    link: string | null;
    secret: string;
}

export interface Accuracy {
    latest: { user: string; song: string; ended: number; expected: number; took: number; right: boolean }[];
    /** How many of the latest took what was expected, then how many of all. */
    lately: number;
    right: number;
    all: number;
}

export interface LogEntry {
    time: number;
    who: string;
    what: string;
    about: string;
}

export interface RunLog {
    error: string | null;
    lines: string[];
}

const person = (name: string) => `/admin/users/${encodeURIComponent(name)}`;
const theirs = (owner: string, song: string) => `/admin/songs/${encodeURIComponent(owner)}/${encodeURIComponent(song)}`;

export const admin = {
    state: () => call<AdminState>("/admin/state"),
    people: () => call<People>("/admin/people"),
    accuracy: () => call<Accuracy>("/admin/accuracy"),
    log: () => call<LogEntry[]>("/admin/log"),
    queue: (change: { places?: number; paused?: boolean }) => call<unknown>("/admin/queue", "POST", change),
    stop: (run: number) => call<unknown>(`/admin/jobs/${run}/stop`, "POST"),
    startAnyway: (run: number) => call<unknown>(`/admin/jobs/${run}/start`, "POST"),
    setAddress: (address: string) => call<{ address: string }>("/admin/address", "PUT", { address }),
    add: (name: string) => call<Invited>("/admin/users", "POST", { name }),
    invite: (name: string) => call<Invited>(`${person(name)}/invitation`, "POST"),
    change: (name: string, change: { disabled?: boolean; space?: number }) => call<unknown>(person(name), "PATCH", change),
    remove: (name: string) => call<unknown>(person(name), "DELETE"),
    removeSong: (owner: string, song: string) => call<unknown>(theirs(owner, song), "DELETE"),
    freeSong: (owner: string, song: string) => call<unknown>(`${theirs(owner, song)}/results`, "DELETE"),
    runLog: (owner: string, song: string) => call<RunLog>(`${theirs(owner, song)}/log`),
};

export const api = {
    me: () => call<Me>("/me"),
    signIn: (name: string, password: string) => call<{ name: string }>("/session", "POST", { name, password }),
    signOut: () => call<unknown>("/session", "DELETE"),
    signOutEverywhere: () => call<unknown>("/sessions", "DELETE"),
    /** Whom an invitation is for. */
    invited: (secret: string) => call<{ name: string }>("/invitation", "POST", { secret }),
    accept: (secret: string, password: string) => call<{ name: string }>("/invitation", "POST", { secret, password }),
    changePassword: (current: string, password: string) => call<unknown>("/password", "PUT", { current, new: password }),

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
            lighter: options.lighter,
        }),
    stop: (id: string) => call<Song>(`${at(id)}/stop`, "POST"),
    audioUrl: (id: string, stem: string) => `/api${at(id)}/audio/${stem}`,
    /** The same recording compressed, to listen to from elsewhere. */
    listenUrl: (id: string, stem: string) => `/api${at(id)}/listen/${stem}`,
    peaks: (id: string, stem: string, points: number, start = 0, end?: number) =>
        call<number[]>(`${at(id)}/peaks/${stem}?points=${points}&start=${start}${end === undefined ? "" : `&end=${end}`}`),

    /** A page of a sheet, or a strip of it, as a PNG ``width`` pixels wide (100 to 2400). */
    sheetUrl: (id: string, page: number, strip: { top?: number; bottom?: number; width?: number } = {}) => {
        const given = Object.entries(strip).filter(([, value]) => value !== undefined);
        return `/api${at(id)}/sheet/${page}?${new URLSearchParams(given.map(([name, value]) => [name, String(value)]))}`;
    },
    /** The first line of a sheet as a PNG, or the top of its first page until its lines are known.
     * ``known`` only makes another address, so that the browser asks again. */
    sheetLineUrl: (id: string, known: boolean, width: number) => `/api${at(id)}/sheet/line?width=${width}${known ? "&known" : ""}`,
    sheetScore: (id: string) => call<SheetScoreInfo>(`${at(id)}/score`),

    question: <V, Q = Question<V>>(id: string, name: Checkpoint) => call<Q>(`${at(id)}/questions/${name}`),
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
        call<{ folder: string | null; files: string[] }>(`${at(id)}/versions/${version}/export`, "POST"),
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
    link: (url: string, progress: (fraction: number) => void) =>
        inLines<{ song: Song }>("/links", { url }, "The link could not be added.", (line) => progress(line.fraction)).then((last) => last.song),

    /** Has the file made and answers where to fetch it. Aborting ``signal`` stops the work. */
    prepareDownload: (id: string, kind: "mix" | "tracks", stems: string[], progress: (fraction: number) => void, signal: AbortSignal) =>
        inLines<{ file: string }>(`${at(id)}/downloads`, { kind, stems }, "The file could not be made.", (line) => progress(line.fraction), signal).then(
            (last) => last.file,
        ),

    /** The notes heard in a few bars. ``progress`` tells how the work goes, also while it waits for
     * its turn. Aborting ``signal`` gives it up. */
    retry: (
        id: string,
        body: { first: number; last: number; source: string; kinds: string[] },
        progress: (job: Job) => void,
        signal: AbortSignal,
    ) =>
        inLines<{ notes: NewNote[] }>(`${at(id)}/retry`, body, "The bars could not be transcribed.", (line) => progress(line.job), signal).then(
            (last) => last.notes,
        ),

    /** A recording, a sheet, or the pictures of one. ``progress`` goes from 0 to 1 while they are sent. */
    upload(files: File[], progress: (fraction: number) => void): Promise<Song> {
        const about = files.map((file) => `filename=${encodeURIComponent(file.name)}`);
        const sizes = files.length > 1 ? files.map((file) => `size=${file.size}`) : [];
        return new Promise((resolve, reject) => {
            const request = new XMLHttpRequest();
            request.open("POST", `/api/songs?${[...about, ...sizes].join("&")}`);
            request.upload.onprogress = (e) => progress(e.loaded / e.total);
            request.onerror = () => reject(new Error(lost()));
            request.onload = () => {
                const data = JSON.parse(request.responseText || "null");
                if (request.status === 200) {
                    resolve(data);
                } else {
                    reject(new Error(data?.detail ?? "The file could not be added."));
                }
            };
            request.send(files.length > 1 ? new Blob(files) : files[0]);
        });
    },
};

/** Calls back with the songs that changed, and after a lost connection returns. */
export function watch(changed: (songs: string[] | "all") => void): () => void {
    let events: EventSource;
    let lost = false;
    let again = 0;
    function open() {
        events = new EventSource("/api/events");
        events.onmessage = (e) => changed(JSON.parse(e.data));
        events.onerror = () => {
            lost = true;
            // The browser tries again by itself, but not after a refusal: the session may be over.
            if (events.readyState === EventSource.CLOSED) {
                api.me().then((now) => (me.value = now), () => {});
                clearTimeout(again);
                again = window.setTimeout(open, 5000);
            }
        };
        events.onopen = () => {
            if (lost) {
                lost = false;
                changed("all");
            }
        };
    }
    open();
    return () => {
        clearTimeout(again);
        events.close();
    };
}
