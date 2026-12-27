<script setup lang="ts">
/** One open song: its name, its steps, and the screen of the current one. */
import { computed, defineAsyncComponent, onMounted, onUnmounted, provide, ref, shallowRef, watch as follow } from "vue";
import { api, type Song, watch } from "../api.ts";
import { go, guard, reached, songHref, type Step, stepFor } from "../common.ts";
import { playerKey } from "../playback/key.ts";
import { Player } from "../playback/player.ts";
import LineupPage from "./LineupPage.vue";
import ListenPage from "./ListenPage.vue";
import PartsPage from "./PartsPage.vue";
import RhythmPage from "./RhythmPage.vue";
import TracksPage from "./TracksPage.vue";
import { tellAbout } from "../notice.ts";
import { me } from "../who.ts";

const TabPage = defineAsyncComponent(() => import("./TabPage.vue"));
interface Named {
    id: Step;
    name: string;
}
const SOUND: Named[] = [
    { id: "lineup", name: "Lineup" },
    { id: "rhythm", name: "Rhythm" },
    { id: "listen", name: "Listen" },
    { id: "parts", name: "Parts" },
    { id: "tab", name: "Tab" },
];
const SHEET: Named[] = [
    { id: "listen", name: "Reading" },
    { id: "tracks", name: "Tracks" },
    { id: "tab", name: "Tab" },
];

const props = defineProps<{ id: string; step: Step | null }>();
const song = ref<Song | null>(null);
const steps = computed(() => (song.value?.source === "sheet" ? SHEET : SOUND));
const error = ref("");
/** Why a run did not go on after an answer. */
const refusal = ref("");
const player = shallowRef<Player | null>(null);
provide(playerKey, player);

function take(next: Song) {
    const before = song.value;
    // The tab it was made from may be gone, but what is being edited stays open until it is saved.
    song.value = step.value === "tab" && guard.unsaved() ? { ...next, ready: true } : next;
    tellAbout(next);
    if (next.job?.active) {
        refusal.value = "";
    }
    // A sheet is as long as its tab, which the page of the tab says.
    player.value ??= new Player(next.duration ?? 0);
    for (const stem of next.source === "sheet" ? [] : ["mix", ...(next.stems ?? []).map((s) => s.id)]) {
        player.value.file(stem, api.audioUrl(next.id, stem), me.value.remote ? api.listenUrl(next.id, stem) : undefined);
    }
    // The run just stopped for a question or finished: show it. A quick one may go from one question
    // to the next without being seen at work.
    const now = next.job?.state;
    const moved = before?.job && (before.job.state !== now || before.waiting !== next.waiting);
    if (step.value === "listen" && moved && (now === "waiting" || now === "finished")) {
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
        document.title = `${song.value.title} · ${steps.value.find((s) => s.id === step.value)!.name}`;
    }
});

/** Saving an answer continues the run from there, asking or not as the song was made. */
async function answered() {
    refusal.value = "";
    try {
        await api.run(props.id);
    } catch (e) {
        refusal.value = `Your answer is saved, but the run did not go on. ${(e as Error).message}`;
    }
    go(songHref(props.id, "listen"));
    await refresh();
}
</script>

<template>
    <div class="page">
        <header>
            <a href="#/" class="small">All songs</a>
            <div class="name">
                <h1>{{ song?.title ?? "" }}</h1>
                <a v-if="song?.url" :href="song.url" :title="song.url" class="source" target="_blank" rel="noopener noreferrer">
                    {{ song.url.replace(/^https?:\/\/(www\.)?/, "") }}
                </a>
            </div>
            <nav v-if="song" aria-label="Steps" class="small">
                <!-- Selected or not, a step has the same content, so choosing one moves none of the others. -->
                <component
                    :is="s.id !== step && reached(song, s.id) ? 'a' : 'span'"
                    v-for="s in steps"
                    :key="s.id"
                    :href="s.id !== step && reached(song, s.id) ? songHref(id, s.id) : undefined"
                    :aria-current="s.id === step ? 'step' : undefined"
                    :class="{ soft: s.id !== step && !reached(song, s.id) }"
                >
                    <svg v-if="reached(song, s.id) && (s.id !== 'listen' || song.ready)" width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
                        <path d="M2 7l3.5 3.5L12 3.5" fill="none" stroke="currentColor" stroke-width="2" />
                    </svg>
                    {{ s.name }}
                </component>
            </nav>
            <div id="actions" class="row" />
        </header>
        <main v-if="error && !song"><p role="alert" class="alert">{{ error }}</p></main>
        <template v-else-if="song && player">
            <ListenPage v-if="step === 'listen'" :song="song" :refusal="refusal" @refresh="refresh" />
            <LineupPage v-else-if="step === 'lineup'" :song="song" @answered="answered" />
            <TracksPage v-else-if="step === 'tracks' && song.source === 'sheet'" :song="song" @answered="answered" />
            <RhythmPage v-else-if="step === 'rhythm' && song.source !== 'sheet'" :song="song" @answered="answered" />
            <PartsPage v-else-if="step === 'parts' && song.source !== 'sheet'" :song="song" @answered="answered" />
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
.name {
    display: flex;
    flex-direction: column;
    min-width: 0;
}
.source {
    /* Cut short past this, so a long link never pushes the steps far away. */
    align-self: flex-start;
    max-width: min(40ch, 100%);
    font-size: 12px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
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
}
nav .soft {
    color: var(--soft);
}
</style>
