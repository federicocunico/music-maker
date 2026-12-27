<script setup lang="ts">
/** The small windows of the tab screen. Adapted from the dialogs of its-mytabs (see THIRD_PARTY.md). */
import { computed, reactive, ref } from "vue";
import type { Kinds } from "../api.ts";
import { colorOf, stringNames, tuningName } from "../common.ts";
import ModalDialog from "../components/ModalDialog.vue";
import { KEYMAP } from "../editor/keymap.ts";
import { BEND_PRESETS } from "../editor/mutations/effects.ts";
import type { Session } from "../review/session.ts";

export type DialogName = "bendDialog" | "trillDialog" | "barDialog" | "tracksDialog" | "help";

const props = defineProps<{ name: DialogName; session: Session; kinds: Kinds }>();
const emit = defineEmits<{ close: [] }>();
const c = props.session.controller;
const at = c.cursor.resolve()!;

type Change = Parameters<Session["run"]>[0];
function apply(...changes: Change[]) {
    if (changes.every((change) => props.session.run(change))) {
        emit("close");
    }
}

// --- bend and trill ---

const bend = ref("bend-full");
function applyBend() {
    const { type, points } = BEND_PRESETS.find((p) => p.id === bend.value)!;
    apply(() => c.applyNoteEffectAtCursor({ kind: "bend", type, points }));
}
const trill = ref((at.note?.fret ?? 0) + 2);

// --- bar ---

const KEYS = ["C♭", "G♭", "D♭", "A♭", "E♭", "B♭", "F", "C", "G", "D", "A", "E", "B", "F♯", "C♯"];
const bar = reactive({
    beats: at.bar.masterBar.timeSignatureNumerator,
    value: at.bar.masterBar.timeSignatureDenominator,
    key: at.bar.keySignature as number,
    minor: at.bar.keySignatureType as number,
    following: true,
    section: at.bar.masterBar.section?.text ?? "",
});
const before = { ...bar };
function applyBar() {
    const changes: Change[] = [];
    if ((bar.beats !== before.beats || bar.value !== before.value) && !props.session.setTime(bar.beats, bar.value, bar.following)) {
        return;
    }
    if (bar.key !== before.key || bar.minor !== before.minor) {
        changes.push(() => c.setKeySignatureAtCursor(bar.key, bar.minor, bar.following));
    }
    if (bar.section.trim() !== before.section) {
        changes.push(() => c.setSectionAtCursor(bar.section.trim() || null));
    }
    apply(...changes);
}

// --- tracks ---

const tracks = computed(() => props.session.state.tracks);
const removing = ref<string | null>(null);
function rename(index: number, e: Event) {
    const name = (e.target as HTMLInputElement).value.trim();
    if (name && name !== tracks.value[index].name) {
        props.session.run(() => c.renameTrackInScore(index, name));
    }
}
function remove(index: number) {
    if (removing.value === tracks.value[index].id) {
        props.session.removeTrack(index);
        removing.value = null;
    } else {
        removing.value = tracks.value[index].id;
    }
}
const addable = computed(() => props.kinds.kinds.filter((k) => k.id !== "drums"));
const added = ref("guitar");
const tuningsOf = (kind: string) => props.kinds.tunings.filter((t) => t.kind === kind);
function add() {
    const kind = addable.value.find((k) => k.id === added.value)!;
    const taken = new Set(tracks.value.map((t) => t.name));
    let name = kind.name;
    for (let n = 2; taken.has(name); n++) {
        name = `${kind.name} ${n}`;
    }
    // A part without strings, such as winds or a voice, is written as a guitar would play it.
    const tuning = [...(tuningsOf(kind.id)[0] ?? tuningsOf("guitar")[0]).strings].reverse();
    props.session.addTrack({ name, program: kind.program, tuning }, kind.id);
}
const tunings = computed(() => {
    void props.session.state.revision;
    return props.session.score.tracks.map((t) => [...t.staves[0].tuning].reverse().join());
});
function retune(index: number, e: Event) {
    const select = e.target as HTMLSelectElement;
    const strings = select.value.split(",").map(Number);
    props.session.retune(index, strings.reverse());
    select.value = tunings.value[index];
}

// --- keys ---

const groups = computed(() => [...new Set(KEYMAP.map((k) => k.group))].map((name) => ({ name, keys: KEYMAP.filter((k) => k.group === name && k.key !== "=") })));
</script>

<template>
    <ModalDialog v-if="name === 'bendDialog'" title="Bend" @close="emit('close')">
        <div class="stack" role="radiogroup" aria-label="Bend">
            <label v-for="p in BEND_PRESETS" :key="p.id" class="row"><input v-model="bend" type="radio" name="bend" :value="p.id" /> {{ p.label }}</label>
        </div>
        <template #actions>
            <button type="button" class="button" @click="emit('close')">Cancel</button>
            <button type="button" class="button primary" @click="applyBend">Apply</button>
        </template>
    </ModalDialog>

    <ModalDialog v-else-if="name === 'trillDialog'" title="Trill" @close="emit('close')">
        <label class="stack">Other fret of the trill <input v-model.number="trill" class="field" type="number" min="0" max="24" /></label>
        <template #actions>
            <button v-if="at.note?.isTrill" type="button" class="button" @click="apply(() => c.applyNoteEffectAtCursor({ kind: 'clearTrill' }))">Remove the trill</button>
            <button type="button" class="button primary" @click="apply(() => c.applyNoteEffectAtCursor({ kind: 'trill', fret: trill, speed: 16 }))">Apply</button>
        </template>
    </ModalDialog>

    <ModalDialog v-else-if="name === 'barDialog'" :title="`Bar ${session.state.bar + 1}`" @close="emit('close')">
        <div class="row">
            <label class="stack">Beats in a bar <input v-model.number="bar.beats" class="field" type="number" min="1" max="32" /></label>
            <label class="stack">Length of a beat
                <select v-model.number="bar.value" class="field"><option v-for="d in [2, 4, 8, 16]" :key="d" :value="d">1/{{ d }}</option></select>
            </label>
            <label class="stack">Key
                <select v-model.number="bar.key" class="field"><option v-for="(k, i) in KEYS" :key="k" :value="i - 7">{{ k }}</option></select>
            </label>
            <label class="stack">Mode
                <select v-model.number="bar.minor" class="field"><option :value="0">major</option><option :value="1">minor</option></select>
            </label>
        </div>
        <label class="row"><input v-model="bar.following" type="checkbox" /> Also change the bars after this one</label>
        <label class="stack">Section that starts here <input v-model="bar.section" class="field" placeholder="For example: Chorus" /></label>
        <template #actions>
            <button type="button" class="button" @click="emit('close')">Cancel</button>
            <button type="button" class="button primary" @click="applyBar">Apply</button>
        </template>
    </ModalDialog>

    <ModalDialog v-else-if="name === 'tracksDialog'" title="Parts and tunings" @close="emit('close')">
        <ul>
            <li v-for="(t, i) in tracks" :key="t.id">
                <span class="color" :style="{ background: colorOf(t.kind) }" />
                <input class="field name" :value="t.name" :aria-label="`Name of part ${i + 1}`" @change="rename(i, $event)" />
                <select v-if="t.strings" class="field" :value="tunings[i]" :aria-label="`Tuning of ${t.name}`" @change="retune(i, $event)">
                    <!-- A sheet can have one that is not in the list. -->
                    <option v-if="!tuningsOf(t.strings < 6 ? 'bass' : 'guitar').some((o) => o.strings.join() === tunings[i])" :value="tunings[i]">
                        {{ stringNames(tunings[i].split(",").map(Number)) }}
                    </option>
                    <option v-for="o in tuningsOf(t.strings < 6 ? 'bass' : 'guitar')" :key="o.name" :value="o.strings.join()">{{ tuningName(o.name) }}</option>
                </select>
                <span v-else />
                <span class="row">
                    <button type="button" class="button" :disabled="i === 0" :aria-label="`Move ${t.name} up`" @click="session.moveTrack(i, i - 1)">↑</button>
                    <button type="button" class="button" :disabled="i === tracks.length - 1" :aria-label="`Move ${t.name} down`" @click="session.moveTrack(i, i + 1)">↓</button>
                    <button type="button" class="button" :disabled="tracks.length < 2" :aria-label="`Remove ${t.name}`" @click="remove(i)">
                        {{ removing === t.id ? "Remove it" : "Remove" }}
                    </button>
                </span>
            </li>
        </ul>
        <p class="small soft">A new tuning keeps the sound of every note and writes the frets again.</p>
        <div class="row">
            <select v-model="added" class="field" aria-label="Instrument of the new part">
                <option v-for="k in addable" :key="k.id" :value="k.id">{{ k.name }}</option>
            </select>
            <button type="button" class="button" @click="add">Add an empty part</button>
        </div>
        <p v-if="session.state.message" role="alert" class="small">{{ session.state.message }}</p>
        <template #actions><button type="button" class="button primary" @click="emit('close')">Done</button></template>
    </ModalDialog>

    <ModalDialog v-else title="Keyboard" @close="emit('close')">
        <p class="small">Click the score first. Numbers write a fret on the string at the cursor.</p>
        <section v-for="g in groups" :key="g.name">
            <h3>{{ g.name }}</h3>
            <dl>
                <template v-for="k in g.keys" :key="k.keyLabel + k.command"><dt class="mono">{{ k.keyLabel }}</dt><dd>{{ k.description }}</dd></template>
            </dl>
        </section>
        <template #actions><button type="button" class="button primary" @click="emit('close')">Close</button></template>
    </ModalDialog>
</template>

<style scoped>
label.stack {
    gap: 6px;
    font-size: 14px;
}
.row:has(> label.stack) {
    align-items: flex-end;
    gap: 14px;
}
li {
    display: grid;
    grid-template-columns: 10px 1fr 130px auto;
    align-items: center;
    gap: 10px;
    padding: 8px 0;
    border-top: 1px solid var(--line);
}
.name {
    min-width: 0;
}
.color {
    width: 10px;
    height: 10px;
    border-radius: 2px;
}
dl {
    display: grid;
    grid-template-columns: 150px 1fr;
    gap: 4px 12px;
    margin: 8px 0 0;
    font-size: 14px;
}
dt {
    color: var(--bright);
}
dd {
    margin: 0;
}
</style>
