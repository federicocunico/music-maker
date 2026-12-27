<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch as follow } from "vue";
import { api, type Checkpoint, type Computer, type Mode, type RunOptions, type SheetSong, type Song, type Voicing, watch } from "../api.ts";
import { clock, count, downloadState, go, roughly, songHref, stepFor, timesOf, waitsFor } from "../common.ts";
import ModalDialog from "../components/ModalDialog.vue";
import ProgressBar from "../components/ProgressBar.vue";
import TopBar from "../components/TopBar.vue";
import WaveForm from "../components/WaveForm.vue";
import { AUDIO_SUFFIXES, PICTURE_SUFFIXES, SHEET_SUFFIXES } from "../contract.ts";
import { tellAbout } from "../notice.ts";
import { doctor } from "../who.ts";

/** What a tab is made from. */
type Way = "sound" | "sheet";
const WAY = "music-maker.way";
const WAYS: { id: Way; name: string; what: string }[] = [
    { id: "sound", name: "GP from Sound", what: "The notes are heard in a recording" },
    { id: "sheet", name: "GP from Sheet", what: "The notes are read from a PDF or a picture" },
];
const FORMATS = new Intl.ListFormat("en-GB", { type: "disjunction" }).format(AUDIO_SUFFIXES.map((s) => s.slice(1).toUpperCase()));

const songs = ref<Song[] | null>(null);
const computer = ref<Computer | null>(null);
// The way used last on this computer.
const way = ref<Way>(localStorage.getItem(WAY) === "sheet" ? "sheet" : "sound");
follow(way, (now) => localStorage.setItem(WAY, now));
/** What was given for each way, so that looking at the other one loses nothing. */
const given = ref<Record<Way, File[]>>({ sound: [], sheet: [] });
const files = computed(() => given.value[way.value]);
const link = ref("");
// Both change how long a song takes or whether it stops to ask, so neither is chosen for the user.
const mode = ref<Mode | null>(null);
const auto = ref<boolean | null>(null);
const lighter = ref(false); // less accurate, perhaps: suggested where the large one does not fit, never chosen
const leadRhythm = ref(false); // experimental, so off until asked for
const harmony = ref(false);
const voicing = ref<Voicing>("jazz");
const over = ref(false);
const sending = ref<string | null>(null);
const error = ref("");

async function refresh() {
    try {
        songs.value = await api.songs();
        songs.value.forEach(tellAbout);
    } catch (e) {
        error.value = (e as Error).message;
    }
}

let stop = () => {};
let left = false; // a download can end after the user has gone to another page
onMounted(() => {
    document.title = "Music Maker";
    void refresh();
    // Known after some seconds, and the page is complete without it.
    api.computer().then((c) => (computer.value = c), () => {});
    stop = watch(() => void refresh());
});
onUnmounted(() => {
    left = true;
    stop();
});

const ends = (file: File, suffixes: readonly string[]) => suffixes.some((s) => file.name.toLowerCase().endsWith(s));

/** Which way a file is for; null when its name does not say, and the server will. */
function wayOf(file: File): Way | null {
    return ends(file, SHEET_SUFFIXES) ? "sheet" : ends(file, AUDIO_SUFFIXES) || /^(audio|video)\//.test(file.type) ? "sound" : null;
}

/** What becomes a song of its own: every file, but pictures together are the pages of one sheet. */
const parcels = computed(() => {
    const pictures = files.value.filter((f) => ends(f, PICTURE_SUFFIXES));
    const others = files.value.filter((f) => !pictures.includes(f)).map((f) => [f]);
    return pictures.length ? [...others, pictures] : others;
});

function choose(list: FileList | null | undefined) {
    over.value = false;
    error.value = "";
    const chosen = [...(list ?? [])];
    const ways = new Set(chosen.map(wayOf).filter((w) => w !== null));
    if (ways.size > 1) {
        error.value = "These are recordings and sheets together. Add them one kind at a time.";
        return;
    }
    way.value = [...ways][0] ?? way.value;
    given.value[way.value] = chosen;
}

/** Chosen in the window of the browser, which would go on showing the names of files that were refused. */
function picked(e: Event) {
    const field = e.target as HTMLInputElement;
    choose(field.files);
    if (error.value) {
        field.value = "";
    }
}

/** What is still to choose before a tab can be made, or nothing. */
const missing = computed(() => {
    const unsure = auto.value === null && "what to do when it is unsure";
    const left = (
        way.value === "sheet"
            ? [!files.value.length && "a sheet", unsure]
            : [!files.value.length && !link.value.trim() && "a song", mode.value === null && "the accuracy", unsure]
    ).filter(Boolean);
    return left.length ? `Still to choose: ${left.join(", ")}.` : "";
});

/** The choices of the way in use. */
function chosen(): RunOptions {
    if (way.value === "sheet") {
        return { auto: auto.value ?? undefined };
    }
    return {
        mode: mode.value ?? undefined,
        auto: auto.value ?? undefined,
        leadRhythm: leadRhythm.value,
        harmony: harmony.value,
        lighter: lighter.value,
        ...(harmony.value ? { voicing: voicing.value } : {}),
    };
}

async function make() {
    const url = way.value === "sound" ? link.value.trim() : "";
    const options = chosen();
    if (sending.value !== null || missing.value) {
        return;
    }
    error.value = "";
    const single = parcels.value.length + (url ? 1 : 0) === 1;
    let last = "";
    try {
        for (const parcel of parcels.value) {
            const what = parcel.length > 1 ? `${parcel.length} pages` : parcel[0].name;
            sending.value = `Adding ${what}`;
            const song = await api.upload(parcel, (f) => (sending.value = `Adding ${what}, ${Math.round(100 * f)}%`));
            await api.run(song.id, options);
            last = song.id;
        }
        given.value[way.value] = []; // added, so a link that fails does not add them twice
        if (url) {
            sending.value = "Downloading";
            const song = await api.link(url, (f) => (sending.value = `Downloading, ${Math.round(100 * f)}%`));
            await api.run(song.id, options);
            last = song.id;
            link.value = "";
        }
        if (single && !left) {
            go(songHref(last, "listen"));
        }
    } catch (e) {
        error.value = (e as Error).message;
    }
    sending.value = null;
    await refresh();
}

// The song whose removal waits to be confirmed.
const doomed = ref<Song | null>(null);
const removing = ref(false);
const refusal = ref("");

function ask(song: Song | null) {
    doomed.value = song;
    refusal.value = "";
}

async function remove() {
    removing.value = true;
    try {
        await api.remove(doomed.value!.id);
        ask(null);
        await refresh();
    } catch (e) {
        refusal.value = (e as Error).message;
    }
    removing.value = false;
}

const busy = (song: Song) => song.job?.active ?? false;

const megabytes = (bytes: number) => `${Math.max(1, Math.round(bytes / 1e6))} MB`;

const onCpu = computed(() => computer.value?.device === "cpu");
const onMac = computed(() => computer.value?.device === "mps");
const lengths = computed(() => (lighter.value ? computer.value?.lighter : computer.value?.lengths));
const times = (m: Mode) => Math.round(lengths.value?.[m] ?? 8);

const ASKS: Record<Checkpoint, string> = { tracks: "which tracks are these?", lineup: "which instruments play?", rhythm: "where are the bars?", parts: "who plays these notes?" };

function state(song: Song): { text: string; action: string; asks?: boolean } {
    const job = song.job;
    if (job?.state === "queued") {
        return { text: waitsFor(job.waits, song.before, song.after), action: "Follow" };
    }
    if (job?.state === "running") {
        if (job.download) {
            const d = downloadState(job.download);
            return { text: d.note ? `${d.label}: ${d.note}` : d.label, action: "Follow" };
        }
        const stage = song.stages.find((s) => s.name === job.stage);
        return { text: stage ? `${stage.title}, ${Math.round(100 * job.fraction)}%` : "Starting", action: "Follow" };
    }
    if (song.ready && !song.waiting) {
        return { text: `Tab ready, ${count(song.doubtful ?? 0, song.source === "sheet" ? "place" : "note")} to check`, action: "Open" };
    }
    if (job?.state === "failed") {
        return { text: "Stopped by an error", action: "See why", asks: true };
    }
    if (song.waiting) {
        return { text: `Question: ${ASKS[song.waiting]}`, action: "Answer", asks: true };
    }
    return { text: "Not finished", action: "Continue" };
}

/** What a song is made from and how long it is; a sheet has a length once its bars are read. */
function about(song: Song): string {
    const length = song.duration === null ? [] : [clock(song.duration)];
    return [...(song.source === "sheet" ? [`Sheet, ${pagesOf(song)}`] : []), ...length, megabytes(song.size)].join(" · ");
}

/** A page that is a picture is read from its pixels, which is said because it can be read less well. */
function pagesOf(song: SheetSong): string {
    const pages = count(song.pages, "page");
    if (!song.pictures) return pages;
    if (song.pictures === song.pages) return `${pages} read as ${song.pages === 1 ? "a picture" : "pictures"}`;
    return `${pages}, ${song.pictures} of them read as ${song.pictures === 1 ? "a picture" : "pictures"}`;
}
/** Whether it is known where the first line of a sheet is. */
const linesFound = (song: Song) => song.stages.some((s) => s.name === "staves" && s.done);

function share(song: Song): number | null {
    return song.ready ? null : song.stages.filter((s) => s.done).length / song.stages.length;
}
</script>

<template>
    <div class="page">
        <TopBar />
        <main>
            <section aria-label="New song" class="new">
                <div role="group" aria-label="What to make the tab from" class="ways">
                    <button v-for="w in WAYS" :key="w.id" type="button" class="way" :aria-pressed="way === w.id" :disabled="!!sending" @click="way = w.id">
                        <strong>{{ w.name }}</strong>{{ w.what }}
                    </button>
                </div>
                <div class="sources">
                    <label
                        class="drop"
                        :class="{ over }"
                        @dragover.prevent="over = true"
                        @dragleave="over = false"
                        @drop.prevent="choose($event.dataTransfer?.files)"
                    >
                        <span class="big">{{ files.length ? files.map((f) => f.name).join(", ") : way === "sheet" ? "Drop a sheet here" : "Drop a song here" }}</span>
                        <span v-if="way === 'sheet'">PDF, PNG or JPEG exported from Guitar Pro, MuseScore or another notation program. Several pictures are the pages of one sheet. Scans and photographs cannot be read.</span>
                        <span v-else>{{ FORMATS }}</span>
                        <input
                            :key="way"
                            type="file"
                            :accept="way === 'sheet' ? SHEET_SUFFIXES.join() : [...AUDIO_SUFFIXES, 'audio/*'].join()"
                            multiple
                            @change="picked"
                        />
                    </label>
                    <label v-if="way === 'sound'" class="stack">
                        <span>Paste a YouTube link</span>
                        <input
                            v-model="link"
                            type="url"
                            class="field"
                            placeholder="https://youtu.be/…"
                            :readonly="!!sending"
                            @keydown.enter="make"
                        />
                    </label>
                </div>
                <div class="options">
                    <div v-if="way === 'sound'" role="group" aria-labelledby="accuracy" class="stack">
                        <h3 id="accuracy">Accuracy</h3>
                        <div class="row">
                            <button type="button" class="choice" :aria-pressed="mode === 'quality'" @click="mode = 'quality'">
                                <strong>Best</strong>Listens four times and keeps what agrees. Takes about {{ times("quality") }} times the length of the song.
                            </button>
                            <button type="button" class="choice" :aria-pressed="mode === 'fast'" @click="mode = 'fast'">
                                <strong>Quick draft</strong>Listens once. Good for a first look; notes are not cross-checked.<template v-if="onCpu || onMac"> Takes about {{ times("fast") }} times the length of the song.</template>
                            </button>
                        </div>
                    </div>
                    <div v-if="way === 'sound'" role="group" aria-labelledby="model" class="stack">
                        <h3 id="model">Transcription model</h3>
                        <label class="feature">
                            <input v-model="lighter" type="checkbox" />
                            <span><strong>Use the lighter model</strong>MuScriptor medium instead of large: the same instruments, in less time and about a quarter of the memory. It may hear fewer notes right. Downloads 1.2 GB the first time.</span>
                        </label>
                        <p v-if="computer?.suggested" class="small suggested">{{ computer.suggested.why }}</p>
                    </div>
                    <div role="group" aria-labelledby="questions" class="stack">
                        <h3 id="questions">When it is unsure</h3>
                        <div class="row">
                            <button type="button" class="choice" :aria-pressed="auto === false" @click="auto = false">
                                <strong>Ask me</strong>{{ way === "sheet" ? "Stops once, at the tracks: what plays them, the tunings and the tempo." : "Stops at the lineup, the rhythm and the parts." }}
                            </button>
                            <button type="button" class="choice" :aria-pressed="auto === true" @click="auto = true">
                                <strong>Decide alone</strong>Never stops. You can change every answer later.
                            </button>
                        </div>
                    </div>
                    <div v-if="way === 'sound'" role="group" aria-labelledby="experimental" class="stack">
                        <h3 id="experimental">Experimental features</h3>
                        <label class="feature">
                            <input v-model="leadRhythm" type="checkbox" />
                            <span><strong>Separate lead and rhythm guitar</strong>Writes a solo as its own part, when one is heard. Takes longer, and downloads 340 MB the first time.</span>
                        </label>
                        <label class="feature">
                            <input v-model="harmony" type="checkbox" />
                            <span><strong>Add a harmony track</strong>Writes the chords after the other tracks of the tab, each with its diagram. Takes a few seconds more.</span>
                        </label>
                        <div v-if="harmony" role="radiogroup" aria-labelledby="shapes" class="shapes">
                            <span id="shapes">Chord shapes</span>
                            <label><input v-model="voicing" type="radio" name="voicing" value="jazz" />Jazz grips</label>
                            <label><input v-model="voicing" type="radio" name="voicing" value="standard" />Open and barre chords</label>
                        </div>
                    </div>
                    <p v-if="way === 'sound' && (onCpu || onMac) && lengths" role="status" class="notice">
                        <template v-if="onMac">Songs are transcribed on the graphics of this Mac.</template>
                        <template v-else>No usable graphics card was found, so songs are transcribed on the CPU.</template>
                        A song of three minutes takes {{ roughly(180 * lengths.quality) }}, or {{ roughly(180 * lengths.fast) }} as a quick draft.
                        <template v-if="onCpu && doctor()"><code>{{ doctor() }}</code> says what to do if this computer has an NVIDIA card.</template>
                    </p>
                    <div class="row">
                        <!-- The tooltip is on the wrapper: a disabled button shows none of its own. -->
                        <span :title="missing || undefined">
                            <button type="button" class="button primary" :disabled="!!missing || !!sending" @click="make">Make the tab</button>
                        </span>
                        <span role="status" class="small">{{ sending ?? missing }}</span>
                    </div>
                </div>
            </section>
            <p v-if="error" role="alert" class="alert">{{ error }}</p>
            <section class="stack">
                <h2>Songs</h2>
                <p v-if="songs?.length === 0" class="soft">Your songs will be listed here.</p>
                <ul v-else>
                    <li v-for="song in songs ?? []" :key="song.id">
                        <div class="title">
                            <strong>{{ song.title }}</strong><span class="mono soft">{{ about(song) }}</span>
                        </div>
                        <div class="sound">
                            <!-- Its first line. -->
                            <img v-if="song.source === 'sheet'" loading="lazy" :src="api.sheetLineUrl(song.id, linesFound(song), 1400)" alt="" />
                            <WaveForm v-else :song="song.id" stem="mix" color="#8a97ad" :height="44" />
                            <div v-if="share(song) !== null" class="veil" :style="{ left: `${100 * share(song)!}%` }" />
                        </div>
                        <div class="state small" :class="{ asks: state(song).asks }">
                            <span>{{ state(song).text }}</span>
                            <span v-if="timesOf(song)" class="soft">{{ timesOf(song) }}</span>
                            <ProgressBar
                                v-if="song.job?.state === 'running'"
                                slim
                                :label="song.job.download ? downloadState(song.job.download).label : `Progress of ${song.title}`"
                                :value="song.job.download ? downloadState(song.job.download).value : song.runProgress"
                            />
                        </div>
                        <a
                            class="button"
                            :class="{ primary: song.ready }"
                            :href="songHref(song.id, stepFor(song))"
                            :aria-label="`${state(song).action} ${song.title}`"
                        >
                            {{ state(song).action }}
                        </a>
                        <span :title="busy(song) ? 'Stop its run before deleting it.' : undefined">
                            <button type="button" class="button quiet delete" :disabled="busy(song)" :aria-label="`Delete ${song.title}`" @click="ask(song)">
                                Delete
                            </button>
                        </span>
                    </li>
                </ul>
            </section>
        </main>
        <ModalDialog v-if="doomed" :title="`Delete “${doomed.title}”?`" @close="ask(null)">
            <p>
                This removes {{ doomed.source === "sheet" ? "the sheet" : "its recording, the separated instruments" }}, your answers, the
                saved versions and the exported tabs. It cannot be undone.
            </p>
            <p v-if="refusal" role="alert" class="small">{{ refusal }}</p>
            <template #actions>
                <button type="button" class="button" @click="ask(null)">Cancel</button>
                <button type="button" class="button primary confirm" :disabled="removing" @click="remove">Delete song</button>
            </template>
        </ModalDialog>
    </div>
</template>

<style scoped>
main {
    width: 100%;
    max-width: 1320px;
    margin: 0 auto;
    padding-top: 36px;
    gap: 44px;
}
.new {
    display: flex;
    flex-wrap: wrap;
    gap: 28px;
}
.ways {
    flex: 1 0 100%;
    display: flex;
    flex-wrap: wrap;
    border: 1px solid var(--line);
    border-radius: 8px;
    overflow: hidden;
}
.way {
    flex: 1 1 260px;
    padding: 14px 20px;
    border: 0;
    border-bottom: 3px solid transparent;
    background: var(--card);
    color: var(--text);
    font-size: 14px;
    text-align: left;
    cursor: pointer;
}
.way strong {
    display: block;
    font-size: 20px;
}
.way:hover:not(:disabled) {
    background: var(--raised);
}
.way[aria-pressed="true"] {
    background: var(--selected);
    border-bottom-color: var(--link);
}
.way:focus-visible {
    outline-offset: -3px;
}
.sources {
    flex: 1 1 420px;
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 14px;
}
.drop {
    flex: 1;
    min-height: 236px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 14px;
    padding: 24px;
    text-align: center;
    border: 2px dashed #5d6a7a;
    border-radius: 8px;
    cursor: pointer;
}
.drop.over {
    border-color: var(--link);
    background: var(--selected);
}
.big {
    font-size: 28px;
    line-height: 1.2;
    font-weight: 600;
    color: var(--bright);
    overflow-wrap: anywhere;
}
input[type="file"] {
    font-size: 14px;
    max-width: 100%;
    color: var(--text);
}
input::file-selector-button {
    font: inherit;
    min-height: 40px;
    padding: 0 14px;
    margin-right: 12px;
    border-radius: 6px;
    border: 1px solid var(--line);
    background: var(--raised);
    color: var(--bright);
    cursor: pointer;
}
.options {
    flex: 1.4 1 520px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 18px;
}
.options .row {
    align-items: stretch;
}
.options > .row {
    align-items: center;
    gap: 16px;
}
.feature {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    padding: 12px 14px;
    border: 1px solid var(--line);
    border-radius: 6px;
    background: var(--raised);
    font-size: 14px;
    line-height: 1.4;
    cursor: pointer;
}
.feature input {
    width: 18px;
    height: 18px;
    margin: 2px 0 0;
    flex: none;
}
.feature strong {
    display: block;
    font-size: 15px;
    color: var(--bright);
}
/* Under its feature, lined up with the feature's text. */
.shapes {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 20px;
    margin: -4px 0 0 44px;
    font-size: 14px;
}
.shapes > span {
    color: var(--soft);
}
.shapes label {
    display: flex;
    align-items: center;
    gap: 6px;
    cursor: pointer;
}
.shapes input {
    margin: 0;
}
h2 {
    font-size: 20px;
}
ul {
    border-bottom: 1px solid var(--line);
}
li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px 24px;
    padding: 18px 0;
    border-top: 1px solid var(--line);
}
.title {
    flex: 1 1 200px;
    display: flex;
    flex-direction: column;
    overflow-wrap: anywhere;
}
.title strong {
    font-size: 17px;
}
.sound {
    flex: 4 1 320px;
    position: relative;
}
/* The whole line, however many staves it has. */
.sound img {
    display: block;
    width: 100%;
    height: 104px;
    object-fit: contain;
    object-position: left;
    background: #fff;
    border-radius: 3px;
}
.veil {
    position: absolute;
    inset: 0;
    background: rgba(13, 16, 21, 0.78);
}
.state {
    flex: 1 1 210px;
    display: flex;
    flex-direction: column;
    gap: 8px;
}
.asks {
    color: var(--doubt);
}
li .button {
    min-width: 104px;
}
</style>
