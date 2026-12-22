<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { api, type Computer, type Song, watch } from "../api.ts";
import { clock, count, downloadState, go, roughly, songHref, stepFor } from "../common.ts";
import ProgressBar from "../components/ProgressBar.vue";
import WaveForm from "../components/WaveForm.vue";

const songs = ref<Song[] | null>(null);
const computer = ref<Computer | null>(null);
const files = ref<File[]>([]);
const link = ref("");
const mode = ref<"quality" | "fast">("quality");
const auto = ref(false);
const over = ref(false);
const sending = ref<string | null>(null);
const error = ref("");

async function refresh() {
    try {
        songs.value = await api.songs();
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

function choose(list: FileList | null | undefined) {
    over.value = false;
    error.value = "";
    files.value = [...(list ?? [])];
}

async function make() {
    const url = link.value.trim();
    if (sending.value !== null || (!files.value.length && !url)) {
        return;
    }
    error.value = "";
    const single = files.value.length + (url ? 1 : 0) === 1;
    let last = "";
    try {
        for (const file of files.value) {
            sending.value = `Adding ${file.name}`;
            const song = await api.upload(file, (f) => (sending.value = `Adding ${file.name}, ${Math.round(100 * f)}%`));
            await api.run(song.id, mode.value, auto.value);
            last = song.id;
        }
        files.value = []; // added, so a link that fails does not add them twice
        if (url) {
            sending.value = "Downloading";
            const song = await api.link(url, (f) => (sending.value = `Downloading, ${Math.round(100 * f)}%`));
            await api.run(song.id, mode.value, auto.value);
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

const onCpu = computed(() => computer.value?.device === "cpu");
const times = (m: "quality" | "fast") => Math.round(computer.value?.lengths[m] ?? 8);

const ASKS = { lineup: "which instruments play?", rhythm: "where are the bars?", parts: "who plays these notes?" };

function state(song: Song): { text: string; action: string; asks?: boolean } {
    const job = song.job;
    if (job?.state === "queued") {
        return { text: `Waiting for ${song.after ?? "another song"} to finish`, action: "Follow" };
    }
    if (job?.state === "running") {
        if (job.download) {
            const d = downloadState(job.download);
            return { text: d.note ? `${d.label}: ${d.note}` : d.label, action: "Follow" };
        }
        const stage = song.stages.find((s) => s.name === job.stage);
        return { text: stage ? `${stage.title}, ${Math.round(100 * job.fraction)}%` : "Starting", action: "Follow" };
    }
    if (song.ready) {
        return { text: `Tab ready, ${count(song.doubtful ?? 0, "note")} to check`, action: "Open" };
    }
    if (job?.state === "failed") {
        return { text: "Stopped by an error", action: "See why", asks: true };
    }
    if (song.waiting) {
        return { text: `Question: ${ASKS[song.waiting]}`, action: "Answer", asks: true };
    }
    return { text: "Not finished", action: "Continue" };
}

function share(song: Song): number | null {
    return song.ready ? null : song.stages.filter((s) => s.done).length / song.stages.length;
}
</script>

<template>
    <div class="page">
        <header>
            <h1>Music Maker</h1>
            <span class="soft small">Running on this computer only</span>
        </header>
        <main>
            <section aria-label="New song" class="new">
                <div class="sources">
                    <label
                        class="drop"
                        :class="{ over }"
                        @dragover.prevent="over = true"
                        @dragleave="over = false"
                        @drop.prevent="choose($event.dataTransfer?.files)"
                    >
                        <span class="big">{{ files.length ? files.map((f) => f.name).join(", ") : "Drop a song here" }}</span>
                        <span>MP3, WAV, FLAC, OGG or M4A</span>
                        <input
                            type="file"
                            accept=".mp3,.wav,.flac,.ogg,.m4a,audio/*"
                            multiple
                            @change="choose(($event.target as HTMLInputElement).files)"
                        />
                    </label>
                    <label class="stack">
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
                    <div role="group" aria-labelledby="accuracy" class="stack">
                        <h3 id="accuracy">Accuracy</h3>
                        <div class="row">
                            <button type="button" class="choice" :aria-pressed="mode === 'quality'" @click="mode = 'quality'">
                                <strong>Best</strong>Listens four times and keeps what agrees. Takes about {{ times("quality") }} times the length of the song.
                            </button>
                            <button type="button" class="choice" :aria-pressed="mode === 'fast'" @click="mode = 'fast'">
                                <strong>Quick draft</strong>Listens once. Good for a first look; notes are not cross-checked.<template v-if="onCpu"> Takes about {{ times("fast") }} times the length of the song.</template>
                            </button>
                        </div>
                    </div>
                    <div role="group" aria-labelledby="questions" class="stack">
                        <h3 id="questions">When it is unsure</h3>
                        <div class="row">
                            <button type="button" class="choice" :aria-pressed="!auto" @click="auto = false">
                                <strong>Ask me</strong>Stops at the lineup, the rhythm and the parts.
                            </button>
                            <button type="button" class="choice" :aria-pressed="auto" @click="auto = true">
                                <strong>Decide alone</strong>Never stops. You can change every answer later.
                            </button>
                        </div>
                    </div>
                    <p v-if="onCpu" role="status" class="notice">
                        No usable graphics card was found, so songs are transcribed on the CPU. A song of three minutes takes
                        {{ roughly(180 * computer!.lengths.quality) }}, or {{ roughly(180 * computer!.lengths.fast) }} as a quick draft.
                        <code>music-maker doctor</code> says what to do if this computer has an NVIDIA card.
                    </p>
                    <div class="row">
                        <button type="button" class="button primary" :disabled="(!files.length && !link.trim()) || !!sending" @click="make">Make the tab</button>
                        <span role="status" class="small">{{ sending ?? (files.length || link.trim() ? "" : "Choose a song first.") }}</span>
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
                            <strong>{{ song.title }}</strong><span class="mono soft">{{ clock(song.duration) }}</span>
                        </div>
                        <div class="sound">
                            <WaveForm :song="song.id" stem="mix" color="#8a97ad" :height="44" />
                            <div v-if="share(song) !== null" class="veil" :style="{ left: `${100 * share(song)!}%` }" />
                        </div>
                        <div class="state small" :class="{ asks: state(song).asks }">
                            <span>{{ state(song).text }}</span>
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
                    </li>
                </ul>
            </section>
        </main>
    </div>
</template>

<style scoped>
header {
    padding: 20px 28px;
    display: flex;
    align-items: baseline;
    gap: 16px;
    border-bottom: 1px solid var(--line);
}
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
.sources {
    flex: 1 1 420px;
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
