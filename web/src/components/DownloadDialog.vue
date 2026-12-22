<script setup lang="ts">
/** Choosing which separated instruments to take away, and how, then waiting for the file. */
import { onUnmounted, ref } from "vue";
import { api } from "../api.ts";
import { colorOf, STEM_NAMES } from "../common.ts";
import ModalDialog from "./ModalDialog.vue";
import ProgressBar from "./ProgressBar.vue";

const props = defineProps<{ song: string; stems: { id: string; kind: string }[] }>();
const emit = defineEmits<{ close: [] }>();

const KINDS = [
    { id: "mix", name: "Download mix", text: "One MP3 with the ticked instruments played together." },
    { id: "tracks", name: "Separate tracks", text: "A zip with one MP3 for each ticked instrument." },
] as const;

const chosen = ref(props.stems.map((s) => s.id));
const kind = ref<"mix" | "tracks">("mix");
const fraction = ref<number | null>(null); // how much of the file is made, while it is being made
const error = ref("");
let waiting: AbortController | null = null;

async function download() {
    error.value = "";
    fraction.value = 0;
    const mine = (waiting = new AbortController());
    try {
        const url = await api.prepareDownload(props.song, kind.value, chosen.value, (f) => (fraction.value = f), mine.signal);
        if (!mine.signal.aborted) {
            const link = document.createElement("a");
            link.href = url;
            link.download = "";
            link.click();
            emit("close");
        }
    } catch (e) {
        if (!mine.signal.aborted) {
            error.value = (e as Error).message;
            fraction.value = null;
        }
    }
}

onUnmounted(() => waiting?.abort());
</script>

<template>
    <ModalDialog title="Download" @close="emit('close')">
        <fieldset class="instruments" :disabled="fraction !== null">
            <legend>Instruments</legend>
            <label v-for="s in stems" :key="s.id" class="row">
                <input v-model="chosen" type="checkbox" :value="s.id" />
                <span class="swatch" :style="{ background: colorOf(s.kind) }" />
                {{ STEM_NAMES[s.id] }}
            </label>
        </fieldset>
        <fieldset class="kinds" :disabled="fraction !== null">
            <legend>As</legend>
            <label v-for="k in KINDS" :key="k.id" class="card" :class="{ on: kind === k.id }">
                <input v-model="kind" type="radio" name="kind" :value="k.id" />
                <span>
                    <strong>{{ k.name }}</strong>
                    <span class="small soft">{{ k.text }}</span>
                </span>
            </label>
        </fieldset>
        <ProgressBar v-if="fraction !== null" label="Preparing the file" :value="fraction" :note="`${Math.round(100 * fraction)}%`" />
        <p v-if="error" role="alert" class="alert">{{ error }}</p>
        <template #actions>
            <button type="button" class="button" @click="emit('close')">Cancel</button>
            <button type="button" class="button primary" :disabled="!chosen.length || fraction !== null" @click="download">Download</button>
        </template>
    </ModalDialog>
</template>

<style scoped>
fieldset {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
    gap: 10px 16px;
    margin: 0;
    padding: 0;
    border: 0;
}
legend {
    margin-bottom: 8px;
    color: var(--bright);
    font-weight: 600;
}
.instruments label {
    cursor: pointer;
}
.swatch {
    width: 10px;
    height: 10px;
    border-radius: 50%;
}
.card {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    padding: 14px;
    border: 1px solid var(--line);
    border-radius: 8px;
    cursor: pointer;
}
.card.on {
    border-color: var(--primary);
    background: var(--raised);
}
.card > span {
    display: flex;
    flex-direction: column;
    gap: 4px;
}
</style>
