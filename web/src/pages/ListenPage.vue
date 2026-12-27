<script setup lang="ts">
/** A song at work: how far it is, and what there is already. For a sheet, this is the step "Reading". */
import { computed, onMounted, ref } from "vue";
import { api, type Checkpoint, type Computer, type RunOptions, type Song } from "../api.ts";
import { clock, colorOf, MODELS, downloadState, once, roughly, songHref, stageOf, stepFor, timesOf, waitsFor } from "../common.ts";
import DownloadDialog from "../components/DownloadDialog.vue";
import PlayButton from "../components/PlayButton.vue";
import ProgressBar from "../components/ProgressBar.vue";
import SheetPages from "../components/SheetPages.vue";
import SongStrip from "../components/SongStrip.vue";
import StemWave from "../components/StemWave.vue";
import { askToTell, notices } from "../notice.ts";
import { usePlayer } from "../playback/key.ts";
import { useSolo } from "../playback/solo.ts";

const props = defineProps<{ song: Song; refusal?: string }>();
const emit = defineEmits<{ refresh: [] }>();
const player = usePlayer();
const solo = useSolo(player);
const error = ref("");
const downloading = ref(false);

const job = computed(() => props.song.job);
const active = computed(() => job.value?.active ?? false);
const stage = computed(() => props.song.stages.find((s) => s.name === job.value?.stage));
const stems = computed(() => once((props.song.stems ?? []).filter((s) => s.active)));

const title = computed(() => {
    if (job.value?.state === "queued") {
        return waitsFor(job.value.waits, props.song.before, props.song.after);
    }
    if (active.value) {
        return stage.value?.title ?? "Starting";
    }
    if (props.song.ready && !props.song.waiting) {
        return "The tab is ready";
    }
    if (props.song.waiting) {
        return `Your answer is needed: the ${props.song.waiting}`;
    }
    return "This song is not finished";
});
const progress = computed(() => (active.value && stage.value ? `${Math.round(100 * job.value!.fraction)}% of this step` : ""));
const download = computed(() => (job.value?.download ? downloadState(job.value.download) : null));
const run = computed(() =>
    job.value?.state === "running" && props.song.runProgress !== null
        ? {
              value: props.song.runProgress,
              note: `${Math.round(100 * props.song.runProgress)}%, ${roughly(props.song.secondsLeft)} left`,
          }
        : null,
);

const ASKED: Record<Checkpoint, string> = { lineup: "Your lineup", rhythm: "Your rhythm", parts: "Your parts", tracks: "Your tracks" };
/** The question that follows each step which asks one. */
const asking = new Map((Object.keys(ASKED) as Checkpoint[]).map((name) => [stageOf(name), name]));
const rows = computed(() =>
    props.song.stages.flatMap((s) => {
        const seconds = job.value?.seconds[s.name];
        const now = active.value && stage.value?.name === s.name;
        const note = now ? `${Math.round(100 * job.value!.fraction)}%` : seconds === undefined ? "" : clock(seconds);
        const rows = [{ key: s.name, title: s.title, state: now ? "now" : s.done ? "done" : "next", note }];
        const question = asking.get(s.name);
        if (question) {
            const confirmed = props.song.confirmed.includes(question);
            const asks = props.song.waiting === question;
            rows.push({
                key: `${s.name}?`,
                title: ASKED[question],
                state: asks ? "now" : s.done ? "done" : "next",
                note: asks ? "waiting for you" : confirmed ? "confirmed" : s.done || props.song.auto ? "decided alone" : "you will be asked",
            });
        }
        return rows;
    }),
);

async function act(what: () => Promise<Song>) {
    error.value = "";
    try {
        await what();
    } catch (e) {
        error.value = (e as Error).message;
    }
    emit("refresh");
}
const start = (options: RunOptions = {}) => act(() => api.run(props.song.id, options));

const computer = ref<Computer | null>(null);
onMounted(() => {
    if (props.song.source === "sheet") {
        return; // no model reads it
    }
    // Known after some seconds, and the page is complete without it.
    api.computer().then((c) => (computer.value = c), () => {});
});
/** What this computer is suited to, beside what the song is made with. */
const suggested = computed(() => {
    const found = computer.value?.suggested;
    if (!found) {
        return "";
    }
    return found.model === props.song.model ? "It is the one suggested for this computer." : found.why;
});
const stop = () => act(() => api.stop(props.song.id));
</script>

<template>
    <main>
        <Teleport to="#actions">
            <button v-if="active" type="button" class="button" @click="stop">Stop</button>
        </Teleport>
        <p v-if="error || refusal" role="alert" class="alert">{{ error || refusal }}</p>
        <section v-if="job?.state === 'failed'" role="alert" class="alert">
            <h2>The run stopped</h2>
            <p>{{ job.error }}</p>
            <div class="row">
                <button type="button" class="button primary" @click="start()">Continue from here</button>
                <button v-if="song.source !== 'sheet' && song.model === 'muscriptor'" type="button" class="button" @click="start({ lighter: true })">Continue with the lighter model</button>
            </div>
        </section>
        <section v-else class="stack">
            <div class="row head">
                <h2>{{ title }}</h2>
                <span class="mono">{{ progress }}</span>
            </div>
            <ProgressBar v-if="download" :label="download.label" :value="download.value" :note="download.note" />
            <ProgressBar v-if="run" label="The whole run" :value="run.value" :note="run.note" />
            <SongStrip
                v-if="song.source !== 'sheet'"
                :song="song.id"
                :duration="song.duration"
                :done="active && stage ? job!.fraction : undefined"
            />
            <p v-if="active && timesOf(song)">{{ timesOf(song) }}.</p>
            <template v-if="active">
                <p class="small soft">You can close this page. The work goes on, and this screen will be where you left it.</p>
                <div v-if="notices === 'ask'" class="row small">
                    <button type="button" class="button" @click="askToTell">Tell me when it needs me</button>
                    <span class="soft">Your browser will notify you while the studio stays open in it.</span>
                </div>
                <p v-else-if="notices === 'on'" class="small soft">Your browser will notify you when it needs you or is ready, while this page stays open.</p>
            </template>
            <div v-else class="row">
                <a v-if="song.ready || song.waiting" class="button primary" :href="songHref(song.id, stepFor(song))">
                    {{ song.waiting ? "Answer" : "Open the tab" }}
                </a>
                <button v-else type="button" class="button primary" @click="start()">Continue</button>
            </div>
        </section>
        <p v-if="song.source !== 'sheet'" class="small model">
            Transcribed with {{ MODELS[song.model] }}. {{ suggested }}
        </p>
        <section v-if="!song.ready && song.exports?.length" class="stack">
            <h3>Tabs exported before</h3>
            <ul class="files">
                <li v-for="f in song.exports" :key="f"><a :href="api.exportUrl(song.id, f)" :download="f">{{ f }}</a></li>
            </ul>
        </section>
        <div class="columns">
            <section class="steps">
                <h3>Steps</h3>
                <ol>
                    <li v-for="r in rows" :key="r.key" :class="r.state">
                        <svg v-if="r.state === 'done'" width="14" height="14" viewBox="0 0 14 14" role="img" aria-label="Done">
                            <path d="M2 7l3.5 3.5L12 3.5" fill="none" stroke="currentColor" stroke-width="2" />
                        </svg>
                        <span v-else class="dot" />
                        <span>{{ r.title }}</span>
                        <span class="mono soft">{{ r.note }}</span>
                    </li>
                </ol>
            </section>
            <section v-if="song.source === 'sheet'" class="stems">
                <h3>{{ song.pages === 1 ? "The page" : `The ${song.pages} pages` }}</h3>
                <SheetPages :song="song.id" :pages="song.pages" />
            </section>
            <section v-else class="stems">
                <div class="row title">
                    <h3>{{ stems.length ? "Already separated: listen to each one" : "The instruments will appear here once they are separated" }}</h3>
                    <button v-if="stems.length" type="button" class="button" @click="downloading = true">Download</button>
                </div>
                <DownloadDialog v-if="downloading" :song="song.id" :stems="stems" @close="downloading = false" />
                <ul class="stack">
                    <li v-for="s in stems" :key="s.id">
                        <PlayButton
                            :name="s.name"
                            :color="colorOf(s.kind)"
                            :on="solo.playing(s.id)"
                            :busy="player.state.loading.includes(s.id)"
                            @click="solo.toggle(s.id, [s.id])"
                        />
                        <span class="name">{{ s.name }}</span>
                        <div class="sound">
                            <StemWave
                                :song="song.id"
                                :stem="s.id"
                                :name="s.name"
                                :chosen="solo.current.value === s.id"
                                :color="colorOf(s.kind)"
                                :height="36"
                                @play="solo.playFrom(s.id, [s.id], $event)"
                            />
                        </div>
                    </li>
                </ul>
                <p v-if="player.state.error" role="alert">{{ player.state.error }}</p>
            </section>
        </div>
    </main>
</template>

<style scoped>
.head {
    justify-content: space-between;
}
.columns {
    display: flex;
    flex-wrap: wrap;
    gap: 40px;
}
h3 {
    margin-bottom: 12px;
}
.title {
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 16px;
}
.title h3 {
    margin-bottom: 0;
}
.files {
    display: flex;
    flex-wrap: wrap;
    gap: 8px 24px;
    overflow-wrap: anywhere;
}
.steps {
    flex: 1 1 340px;
}
.steps li {
    display: grid;
    grid-template-columns: 20px 1fr auto;
    align-items: center;
    gap: 12px;
    padding: 8px 0;
}
.steps svg {
    color: var(--good);
}
.dot {
    width: 10px;
    height: 10px;
    margin-left: 2px;
    border-radius: 50%;
    border: 1px solid var(--soft);
}
.next {
    color: var(--soft);
}
.now {
    color: var(--bright);
    font-weight: 600;
}
.now .dot {
    background: var(--bright);
    border-color: var(--bright);
}
.stems {
    min-width: 0;
    flex: 1.6 1 520px;
}
.stems li {
    display: flex;
    align-items: center;
    gap: 14px;
}
.name {
    width: 120px;
    flex: none;
    color: var(--bright);
}
.sound {
    flex: 1 1 auto;
    min-width: 0;
}
</style>
