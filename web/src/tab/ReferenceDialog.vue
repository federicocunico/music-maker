<script setup lang="ts">
/** Bars kept as right, to measure how accurate the transcription is. */
import { reactive, ref } from "vue";
import { api, type ReferenceInfo } from "../api.ts";
import { base64, count } from "../common.ts";
import ModalDialog from "../components/ModalDialog.vue";
import { doctor } from "../who.ts";
import type { Session } from "../review/session.ts";

const props = defineProps<{ song: string; session: Session; first: number; last: number }>();
const emit = defineEmits<{ close: [] }>();

const tracks = props.session.state.tracks;
const shown = tracks[props.session.state.track];
const form = reactive({
    first: props.first + 1,
    last: props.last + 1,
    tracks: Object.fromEntries(tracks.map((t) => [t.name, t === shown])) as Record<string, boolean>,
    from: 1,
});
const list = ref<ReferenceInfo[]>([]);
const error = ref("");
const done = ref("");
const busy = ref(false);
const file = ref<File | null>(null);

async function attempt(work: () => Promise<string>) {
    busy.value = true;
    error.value = done.value = "";
    try {
        done.value = await work();
        list.value = await api.references(props.song);
    } catch (e) {
        error.value = (e as Error).message;
    } finally {
        busy.value = false;
    }
}
void attempt(async () => "");

const chosen = () => tracks.filter((t) => form.tracks[t.name]).map((t) => t.name);

function keep() {
    void attempt(async () => {
        if (!chosen().length) {
            throw new Error("Choose at least one part.");
        }
        const { gp, review } = props.session.export();
        const made = await api.markReference(props.song, {
            gp: base64(gp),
            barTimes: props.session.times(),
            kinds: review.tracks.map((t) => t.kind),
            first: Math.min(form.first, form.last),
            last: Math.max(form.first, form.last),
            tracks: chosen(),
        });
        return `Kept ${count(made.count, "note")} as right.`;
    });
}

function importTab() {
    void attempt(async () => {
        if (!file.value) {
            throw new Error("Choose a Guitar Pro file first.");
        }
        const made = await api.importReference(props.song, file.value, form.from);
        return `Imported ${count(made.count, "note")}.`;
    });
}

const remove = (r: ReferenceInfo) => void attempt(async () => (await api.removeReference(props.song, r.id), ""));
</script>

<template>
    <ModalDialog title="Notes known to be right" @close="emit('close')">
        <p>
            Bars you have checked can be kept as right, to measure how many notes the transcription gets right<template
                v-if="doctor()"
            > with <code>music-maker evaluate</code></template>. They are copied: editing the tab later does not change them.
        </p>
        <form class="stack" @submit.prevent="keep">
            <div class="row">
                <label>Bars <input v-model.number="form.first" class="field" type="number" min="1" aria-label="First bar to keep" /></label>
                <label>to <input v-model.number="form.last" class="field" type="number" min="1" aria-label="Last bar to keep" /></label>
            </div>
            <fieldset class="row">
                <legend class="small">Parts that are right in these bars</legend>
                <label v-for="t in tracks" :key="t.id" class="check"><input v-model="form.tracks[t.name]" type="checkbox" /> {{ t.name }}</label>
            </fieldset>
            <div><button type="submit" class="button primary" :disabled="busy">Keep as right</button></div>
        </form>

        <form class="stack" @submit.prevent="importTab">
            <h3>Or import a correct tab of this song</h3>
            <div class="row">
                <input type="file" accept=".gp,.gpx,.gp5,.gp4,.gp3" aria-label="Guitar Pro file" @change="file = ($event.target as HTMLInputElement).files?.[0] ?? null" />
                <label>It starts at bar <input v-model.number="form.from" class="field" type="number" min="1" aria-label="Bar where the tab starts" /></label>
                <button type="submit" class="button" :disabled="busy">Import</button>
            </div>
        </form>

        <p v-if="error" role="alert" class="small">{{ error }}</p>
        <p v-else-if="done" role="status" class="small">{{ done }}</p>

        <section v-if="list.length" class="stack">
            <h3>Kept so far</h3>
            <ul class="stack">
                <li v-for="r in list" :key="r.id" class="row small">
                    <span class="grow">{{ r.label }} · {{ count(r.count, "note") }}</span>
                    <button type="button" class="button quiet" :aria-label="`Delete ${r.label}`" @click="remove(r)">Delete</button>
                </li>
            </ul>
        </section>
        <template #actions>
            <button type="button" class="button" @click="emit('close')">Close</button>
        </template>
    </ModalDialog>
</template>

<style scoped>
form {
    margin-top: 18px;
}
input[type="number"] {
    width: 76px;
}
fieldset {
    border: 0;
    padding: 0;
    margin: 0;
    flex-wrap: wrap;
}
legend {
    margin-bottom: 6px;
    color: var(--soft);
}
.check {
    display: flex;
    align-items: center;
    gap: 6px;
}
.grow {
    flex: 1;
}
h3 {
    margin: 0;
}
section {
    margin-top: 18px;
}
</style>
