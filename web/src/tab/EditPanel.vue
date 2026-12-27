<script setup lang="ts">
/**
 * Every way to change the tab by hand. The groups follow EditorSidebar.vue of
 * its-mytabs (see THIRD_PARTY.md); the buttons run the same commands as the keys.
 */
import * as alphaTab from "@coderline/alphatab";
import { computed, ref } from "vue";
import { keyLabelFor } from "../editor/keymap.ts";
import { drumsOf, noteName, pitchOf } from "../review/notes.ts";
import type { Session } from "../review/session.ts";
import { placeText } from "./words.ts";

const props = defineProps<{ session: Session; range: { first: number; last: number } }>();
const emit = defineEmits<{ command: [name: string, arg?: number] }>();

const { AccentuationType, BendType, GraceType, HarmonicType, SlideOutType, VibratoType } = alphaTab.model;
const DURATIONS = [1, 2, 4, 8, 16, 32].map((value) => ({ value, label: value === 1 ? "1" : `1/${value}` }));

const track = computed(() => props.session.state.tracks[props.session.state.track]);
const at = computed(() => (props.session.state.revision < 0 ? null : props.session.controller.cursor.resolve()));
const note = computed(() => at.value?.note ?? null);
const place = computed(() =>
    at.value ? placeText(props.session.state.bar, at.value.beat.playbackStart, at.value.bar.masterBar.timeSignatureDenominator, note.value) : "",
);
const fill = computed(() => {
    const state = props.session.state.revision < 0 ? null : props.session.controller.barFill();
    return !state || state.used === state.capacity ? "" : state.used < state.capacity ? "This bar is too short." : "This bar is too long.";
});

interface Item {
    command: string;
    label: string;
    title: string;
    on?: boolean;
}
const groups = computed(() => {
    void props.session.state.revision;
    const n = note.value;
    const b = at.value?.beat;
    const strings = track.value.strings > 0;
    const effects: Item[] = [
        { command: "toggleHammer", label: "Hammer", title: "Hammer-on or pull-off to the next note", on: n?.isHammerPullOrigin },
        { command: "toggleSlideShift", label: "Slide", title: "Slide to the next note and pick it", on: n?.slideOutType === SlideOutType.Shift },
        { command: "toggleSlideLegato", label: "Legato slide", title: "Slide to the next note without picking it", on: n?.slideOutType === SlideOutType.Legato },
        { command: "bendDialog", label: "Bend…", title: "Bend", on: !!n && n.bendType !== BendType.None },
        { command: "cycleVibrato", label: "Vibrato", title: "None, slight, wide", on: !!n && n.vibrato !== VibratoType.None },
        { command: "togglePalmMute", label: "Palm mute", title: "Palm mute", on: n?.isPalmMute },
        { command: "toggleLetRing", label: "Let ring", title: "Let ring", on: n?.isLetRing },
        { command: "toggleDead", label: "Dead note", title: "Dead note", on: n?.isDead },
        { command: "cycleHarmonic", label: "Harmonic", title: "Natural, artificial, pinch, tap", on: !!n && n.harmonicType !== HarmonicType.None },
        { command: "toggleTap", label: "Tapping", title: "Tapping", on: b?.tap },
        { command: "trillDialog", label: "Trill…", title: "Trill", on: n?.isTrill },
    ];
    const both: Item[] = [
        { command: "toggleGhost", label: "Ghost", title: "Ghost note", on: n?.isGhost },
        { command: "toggleStaccato", label: "Staccato", title: "Staccato", on: n?.isStaccato },
        { command: "cycleAccent", label: "Accent", title: "None, normal, heavy", on: !!n && n.accentuated !== AccentuationType.None },
        { command: "cycleTremolo", label: "Tremolo", title: "Tremolo: off, eighths, sixteenths, thirty-seconds", on: b?.isTremolo },
        { command: "cycleGrace", label: "Grace note", title: "None, before the beat, on the beat", on: !!b && b.graceType !== GraceType.None },
    ];
    return [
        {
            name: "Note and beat",
            items: [
                { command: "deleteNote", label: "Delete note", title: "Delete the note at the cursor" },
                ...(strings ? [{ command: "toggleTie", label: "Tie", title: "Tie to the previous note on this string", on: n?.isTieDestination }] : []),
                { command: "toggleRest", label: "Rest", title: "Turn the beat into a rest", on: b?.isRest },
                { command: "insertBeat", label: "Insert beat", title: "Insert a beat before the cursor" },
                { command: "deleteBeat", label: "Delete beat", title: "Delete the whole beat" },
            ] as Item[],
        },
        { name: "Effects", items: strings ? [...effects, ...both] : both },
        {
            name: "Bars",
            items: [
                { command: "insertBar", label: "Insert bar", title: "Insert a bar before this one, in every part" },
                { command: "deleteBar", label: "Delete bar", title: "Delete this bar from every part" },
                { command: "barDialog", label: "Bar settings…", title: "Time signature, key, section name" },
            ] as Item[],
        },
    ];
});
function title(item: Item): string {
    const key = keyLabelFor(item.command);
    return key ? `${item.title} (${key})` : item.title;
}

// --- moving bars to another part ---

const others = computed(() =>
    track.value.percussion ? [] : props.session.state.tracks.map((t, index) => ({ ...t, index })).filter((t) => !t.percussion && t.index !== props.session.state.track),
);
const target = ref<number | null>(null);
const bars = computed(() => {
    const { first, last } = props.range;
    return first === last ? `bar ${first + 1}` : `bars ${first + 1} to ${last + 1}`;
});
function moveBars() {
    const to = others.value.find((t) => t.index === target.value) ?? others.value[0];
    const notes = props.session.notesIn(props.range.first, props.range.last);
    if (!notes.length) {
        props.session.state.message = `There are no notes in ${bars.value}.`;
        return;
    }
    props.session.give(notes, to.index);
}

// --- parts without strings ---

const drums = computed(() => drumsOf(props.session.score.tracks[props.session.state.track]));
const added = ref(60);
const pitches = Array.from({ length: 61 }, (_, i) => 36 + i);
</script>

<template>
    <div class="edit">
        <div>
            <p class="small" aria-live="polite">{{ place }}</p>
            <p v-if="fill" class="small warn">{{ fill }}</p>
        </div>

        <section>
            <h3>Duration</h3>
            <div class="row" role="group" aria-label="Duration">
                <button
                    v-for="d in DURATIONS"
                    :key="d.value"
                    type="button"
                    class="chip"
                    :aria-pressed="at?.beat.duration === d.value"
                    @click="emit('command', 'setDuration', d.value)"
                >
                    {{ d.label }}
                </button>
                <button type="button" class="chip" :aria-pressed="(at?.beat.dots ?? 0) > 0" title="Dotted note (.)" @click="emit('command', 'toggleDot')">Dotted</button>
            </div>
        </section>

        <section v-if="track.strings">
            <h3>Fret</h3>
            <p class="small">Click a string and type the fret number.</p>
            <div v-if="note" class="row"><button type="button" class="chip" @click="session.changePosition(note)">Same note on another string</button></div>
        </section>
        <section v-else-if="track.percussion">
            <h3>Add to this beat</h3>
            <div class="row">
                <button v-for="p in drums.kit" :key="p" type="button" class="chip" @click="session.addPitch(p)">{{ noteName(p, true) }}</button>
            </div>
            <details v-if="drums.more.length">
                <summary>More sounds</summary>
                <div class="row">
                    <button v-for="p in drums.more" :key="p" type="button" class="chip" @click="session.addPitch(p)">{{ noteName(p, true) }}</button>
                </div>
            </details>
        </section>
        <section v-else>
            <h3>Pitch</h3>
            <div class="row">
                <template v-if="note">
                    <button type="button" class="chip" @click="session.changePitch(note, pitchOf(note) + 1)">Higher</button>
                    <button type="button" class="chip" @click="session.changePitch(note, pitchOf(note) - 1)">Lower</button>
                </template>
                <select v-model.number="added" class="field" aria-label="Note to add">
                    <option v-for="p in pitches" :key="p" :value="p">{{ noteName(p, false) }}</option>
                </select>
                <button type="button" class="chip" @click="session.addPitch(added)">Add to this beat</button>
            </div>
        </section>

        <section v-for="g in groups" :key="g.name">
            <h3>{{ g.name }}</h3>
            <div class="row">
                <button v-for="i in g.items" :key="i.command" type="button" class="chip" :aria-pressed="i.on ?? undefined" :title="title(i)" @click="emit('command', i.command)">
                    {{ i.label }}
                </button>
            </div>
        </section>

        <section v-if="others.length">
            <h3>Move {{ bars }} to another part</h3>
            <div class="row">
                <select v-model.number="target" class="field" aria-label="Part that gets the notes">
                    <option v-for="t in others" :key="t.id" :value="t.index">{{ t.name }}</option>
                </select>
                <button type="button" class="chip" @click="moveBars">Move the notes</button>
            </div>
            <p class="small soft">Choose the bars above the score, or click one bar and shift-click another.</p>
        </section>

        <section>
            <h3>Song</h3>
            <div class="row">
                <button type="button" class="chip" @click="emit('command', 'tracksDialog')">Parts and tunings…</button>
                <button type="button" class="chip" @click="emit('command', 'help')">Keyboard…</button>
                <button v-if="!session.sheet" type="button" class="chip" @click="emit('command', 'referenceDialog')">Notes known to be right…</button>
            </div>
        </section>
    </div>
</template>

<style scoped>
.edit {
    display: flex;
    flex-direction: column;
    gap: 18px;
}
h3 {
    font-size: 14px;
    color: var(--soft);
    margin-bottom: 8px;
}
.row {
    gap: 6px;
}
.chip {
    min-height: 32px;
    padding: 0 10px;
    border-radius: 6px;
    border: 1px solid var(--line);
    background: var(--raised);
    font-size: 13px;
    cursor: pointer;
}
.chip:hover {
    border-color: var(--soft);
}
.chip[aria-pressed="true"] {
    background: var(--selected);
    border-color: var(--link);
    color: #fff;
    font-weight: 600;
}
.field {
    min-height: 32px;
    font-size: 13px;
}
.warn {
    color: var(--doubt);
}
details {
    margin-top: 10px;
}
summary {
    font-size: 13px;
    color: var(--link);
    cursor: pointer;
}
summary + .row {
    margin-top: 8px;
}
section > p + .row,
section > .row + p {
    margin-top: 8px;
}
</style>
