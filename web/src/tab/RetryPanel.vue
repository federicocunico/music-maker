<script setup lang="ts">
/** Transcribe the chosen bars of the shown part again, then compare the two versions by ear. */
import { computed, onUnmounted, reactive, ref, watch } from "vue";
import { api, type Job, type Kinds, type Song, type StemId } from "../api.ts";
import { count, downloadState, waitsFor } from "../common.ts";
import ProgressBar from "../components/ProgressBar.vue";
import type { Session } from "../review/session.ts";

const props = defineProps<{ song: Song; session: Session; range: { first: number; last: number }; kinds: Kinds; heard: StemId | null }>();

const here = computed(() => props.session.state.tracks[props.session.state.track]);
const sources = computed(() => [{ id: "mix", name: "Whole recording" }, ...(props.song.stems ?? []).filter((s) => s.id !== "drums")]);
const instruments = computed(() => props.kinds.kinds.filter((k) => k.id !== "drums"));
const form = reactive({ source: "mix", kinds: {} as Record<string, boolean> });
watch(
    here,
    (part) => {
        form.kinds = Object.fromEntries(instruments.value.map((k) => [k.id, k.id === part?.kind]));
        form.source = sources.value.find((s) => s.id === props.heard)?.id ?? "mix";
    },
    { immediate: true },
);
const job = ref<Job | null>(null);
const busy = ref(false);
let giveUp = new AbortController();
onUnmounted(() => giveUp.abort());
const error = ref("");
const download = computed(() => (job.value?.download ? downloadState(job.value.download) : null));
const bars = computed(() => (props.range.first === props.range.last ? `bar ${props.range.first + 1}` : `bars ${props.range.first + 1} to ${props.range.last + 1}`));
const alternative = computed(() => props.session.state.alternative);
const partOf = (id: string) => props.session.state.tracks.find((t) => t.id === id)?.name ?? id;

async function listen() {
    const kinds = Object.keys(form.kinds).filter((k) => form.kinds[k]);
    if (!kinds.length) {
        error.value = "Choose at least one instrument.";
        return;
    }
    busy.value = true;
    job.value = null;
    giveUp = new AbortController();
    const { signal } = giveUp;
    error.value = "";
    const { first, last } = props.range;
    const track = here.value.id;
    try {
        const notes = await api.retry(props.song.id, { first, last, source: form.source, kinds }, (now) => (job.value = now), signal);
        if (!props.session.tryAlternative(track, first, last, notes)) {
            error.value = props.session.state.message || "The new notes could not be written.";
        }
    } catch (e) {
        error.value = signal.aborted ? "" : (e as Error).message;
    } finally {
        busy.value = false;
    }
}
</script>

<template>
    <section v-if="alternative" class="stack" aria-label="Bars transcribed again">
        <h3>{{ partOf(alternative.track) }}, bars {{ alternative.first + 1 }} to {{ alternative.last + 1 }} transcribed again</h3>
        <p class="small">
            Now in the tab: <strong>{{ alternative.showing === "new" ? "the new notes" : "the notes from before" }}</strong>. Repeat these bars and switch while they play.
            <template v-if="alternative.skipped">{{ count(alternative.skipped, "new note") }} could not be played with the others and were left out.</template>
        </p>
        <div class="row">
            <button type="button" class="button" @click="session.compare()">
                {{ alternative.showing === "new" ? "Hear the notes from before" : "Hear the new notes" }}
            </button>
            <button type="button" class="button primary" @click="session.settle()">
                {{ alternative.showing === "new" ? "Keep the new notes" : "Keep the notes from before" }}
            </button>
        </div>
    </section>
    <form v-else-if="!here.percussion" class="stack" aria-label="Transcribe again" @submit.prevent="listen">
        <h3>Transcribe {{ bars }} of {{ here.name }} again</h3>
        <label class="row small"
            >Listen to
            <select v-model="form.source" class="field" aria-label="Recording to listen to">
                <option v-for="s in sources" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select>
        </label>
        <fieldset class="row">
            <legend class="small soft">Instruments to listen for</legend>
            <label v-for="k in instruments" :key="k.id" class="check small"><input v-model="form.kinds[k.id]" type="checkbox" /> {{ k.name }}</label>
        </fieldset>
        <div class="row">
            <button type="submit" class="button" :disabled="busy">{{ busy ? "Listening…" : "Listen again" }}</button>
            <button v-if="busy" type="button" class="button quiet" @click="giveUp.abort()">Stop</button>
        </div>
        <ProgressBar v-if="busy && job?.state === 'running'" :label="download?.label ?? 'Listening to these bars'" :value="download ? download.value : job.fraction" :note="download?.note ?? 'up to a minute'" />
        <p v-else-if="busy" class="small soft" role="status">{{ job ? waitsFor(job.waits) : "Starting" }}</p>
        <p v-if="error" role="alert" class="small">{{ error }}</p>
    </form>
</template>

<style scoped>
section,
form {
    padding-top: 14px;
    border-top: 1px solid var(--line);
}
h3 {
    font-size: 14px;
    margin: 0;
}
fieldset {
    border: 0;
    padding: 0;
    margin: 0;
    flex-wrap: wrap;
    gap: 6px 12px;
}
legend {
    margin-bottom: 6px;
}
.check {
    display: flex;
    align-items: center;
    gap: 6px;
}
</style>
