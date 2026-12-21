<script setup lang="ts">
/** One open song: its name, the five steps, and the screen of the current one. */
import { computed, defineAsyncComponent, onMounted, onUnmounted, provide, ref, shallowRef, watch as follow } from "vue";
import { api, type Song, watch } from "../api.ts";
import { go, reached, songHref, type Step, stepFor } from "../common.ts";
import { playerKey } from "../playback/key.ts";
import { Player } from "../playback/player.ts";
import LineupPage from "./LineupPage.vue";
import ListenPage from "./ListenPage.vue";
import PartsPage from "./PartsPage.vue";
import RhythmPage from "./RhythmPage.vue";

const TabPage = defineAsyncComponent(() => import("./TabPage.vue"));
const STEPS: { id: Step; name: string }[] = [
    { id: "lineup", name: "Lineup" },
    { id: "rhythm", name: "Rhythm" },
    { id: "listen", name: "Listen" },
    { id: "parts", name: "Parts" },
    { id: "tab", name: "Tab" },
];

const props = defineProps<{ id: string; step: Step | null }>();
const song = ref<Song | null>(null);
const error = ref("");
const player = shallowRef<Player | null>(null);
provide(playerKey, player);

function take(next: Song) {
    const before = song.value?.job?.state;
    song.value = next;
    player.value ??= new Player(next.duration);
    for (const stem of ["mix", ...(next.stems ?? []).map((s) => s.id)]) {
        player.value.file(stem, api.audioUrl(next.id, stem));
    }
    // The run just stopped for a question or finished: show it.
    const now = next.job?.state;
    if (step.value === "listen" && before && before !== now && (now === "waiting" || now === "finished")) {
        go(songHref(next.id, stepFor(next)));
    }
}

async function refresh() {
    try {
        take(await api.song(props.id));
        error.value = "";
    } catch (e) {
        error.value = (e as Error).message;
    }
}

let stop = () => {};
onMounted(() => {
    void refresh();
    stop = watch((names) => {
        if (names === "all" || names.includes(props.id)) {
            void refresh();
        }
    });
});
onUnmounted(() => {
    stop();
    player.value?.close();
});

const step = computed<Step>(() => {
    const asked = props.step;
    if (song.value && (!asked || !reached(song.value, asked))) {
        return stepFor(song.value);
    }
    return asked ?? "listen";
});
follow(step, () => {
    player.value?.pause();
    player.value?.setLoop(null);
    player.value?.setSpeed(1);
});
follow([song, step], () => {
    if (song.value) {
        document.title = `${song.value.title} · ${STEPS.find((s) => s.id === step.value)!.name}`;
    }
});

/** Saving an answer continues the run from there. */
async function answered() {
    await api.run(props.id, song.value!.mode, false);
    go(songHref(props.id, "listen"));
    await refresh();
}
</script>

<template>
    <div class="page">
        <header>
            <a href="#/" class="small">All songs</a>
            <h1>{{ song?.title ?? "" }}</h1>
            <nav v-if="song" aria-label="Steps" class="small">
                <template v-for="s in STEPS" :key="s.id">
                    <span v-if="s.id === step" aria-current="step">{{ s.name }}</span>
                    <a v-else-if="reached(song, s.id)" :href="songHref(id, s.id)">
                        <svg v-if="s.id !== 'listen' || song.ready" width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
                            <path d="M2 7l3.5 3.5L12 3.5" fill="none" stroke="currentColor" stroke-width="2" />
                        </svg>
                        {{ s.name }}
                    </a>
                    <span v-else class="soft">{{ s.name }}</span>
                </template>
            </nav>
            <div id="actions" class="row" />
        </header>
        <main v-if="error && !song"><p role="alert" class="alert">{{ error }}</p></main>
        <template v-else-if="song && player">
            <ListenPage v-if="step === 'listen'" :song="song" @refresh="refresh" />
            <LineupPage v-else-if="step === 'lineup'" :song="song" @answered="answered" />
            <RhythmPage v-else-if="step === 'rhythm'" :song="song" @answered="answered" />
            <PartsPage v-else-if="step === 'parts'" :song="song" @answered="answered" />
            <TabPage v-else :song="song" />
        </template>
    </div>
</template>

<style scoped>
header {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px 24px;
    min-height: 69px;
    padding: 14px 28px;
    border-bottom: 1px solid var(--line);
}
nav {
    flex: 1 1 360px;
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
}
nav > * {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 8px 12px;
    border-radius: 6px;
    color: var(--text);
    text-decoration: none;
}
nav [aria-current] {
    background: var(--bright);
    color: var(--bg);
    font-weight: 600;
}
nav .soft {
    color: var(--soft);
}
</style>
