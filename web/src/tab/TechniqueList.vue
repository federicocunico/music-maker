<script setup lang="ts">
/** Playing techniques heard in the stem, with a switch for each kind. */
import { computed, reactive, watch } from "vue";
import type { Technique, TechniqueSuggestion } from "../api.ts";
import { count } from "../common.ts";
import { beatName, noteName } from "../review/notes.ts";
import type { Session } from "../review/session.ts";

const props = defineProps<{ session: Session; missing: boolean; looking: boolean }>();
const emit = defineEmits<{ look: [] }>();

const NAMES: Record<Technique, [string, string]> = {
    bend: ["Bend", "Bends"],
    slide: ["Slide", "Slides"],
    hammer: ["Hammer-on", "Hammer-ons"],
    pull: ["Pull-off", "Pull-offs"],
    vibrato: ["Vibrato", "Vibrato"],
    palm_mute: ["Palm mute", "Palm mutes"],
};
const KEY = "music-maker.hidden-techniques";
const hidden = reactive(new Set<string>(JSON.parse(localStorage.getItem(KEY) ?? "[]") as string[]));
watch(hidden, () => localStorage.setItem(KEY, JSON.stringify([...hidden])));

const all = computed(() => (props.session.state.revision < 0 ? [] : props.session.techniquesHere()));
const shown = computed(() => all.value.filter((t) => !hidden.has(t.technique)));
const kinds = computed(() => (Object.keys(NAMES) as Technique[]).filter((k) => all.value.some((t) => t.technique === k)));
const here = computed(() => shown.value.filter((t) => t.notes[0].bar === props.session.state.bar));
const denominator = computed(() => props.session.score.masterBars[props.session.state.bar]?.timeSignatureDenominator ?? 4);
const named = (pitch: number) => noteName(pitch, false);

function describe(t: TechniqueSuggestion): string {
    const [a, b] = t.notes;
    const what =
        t.technique === "bend"
            ? `${named(a.pitch)} bent up ${t.amount === 2 ? "a whole tone" : t.amount === 1 ? "a semitone" : `${t.amount} semitones`}`
            : b
              ? `${NAMES[t.technique][0]} from ${named(a.pitch)} to ${named(b.pitch)}`
              : `${NAMES[t.technique][0]} on ${named(a.pitch)}`;
    const moved = t.notes.some((n) => n.place) ? ", on another string" : "";
    return `${what}${moved}, beat ${beatName(a.tick, denominator.value)}`;
}

function toggle(kind: Technique) {
    if (hidden.has(kind)) {
        hidden.delete(kind);
    } else {
        hidden.add(kind);
    }
}

/** The next bar with a technique, after the cursor and around. */
function next() {
    const { bar } = props.session.state;
    const after = shown.value.find((t) => t.notes[0].bar > bar) ?? shown.value[0];
    if (after) {
        props.session.showTechnique(after);
    }
}
</script>

<template>
    <section v-if="missing" class="stack techniques" aria-label="Playing techniques">
        <h3>Playing techniques</h3>
        <p class="small soft">Bends, slides, hammer-ons, vibrato and palm mutes have not been looked for in this song yet.</p>
        <div>
            <button type="button" class="button" :disabled="looking" @click="emit('look')">{{ looking ? "Listening…" : "Look for them" }}</button>
        </div>
    </section>
    <section v-else-if="all.length" class="stack techniques" aria-label="Playing techniques">
        <div class="row steps">
            <h3>Playing techniques: {{ shown.length }} heard in this part</h3>
            <button type="button" class="button" :disabled="!shown.length" @click="next">Next</button>
        </div>
        <div class="row switches" role="group" aria-label="Techniques to show">
            <button v-for="k in kinds" :key="k" type="button" class="chip" :aria-pressed="!hidden.has(k)" @click="toggle(k)">{{ NAMES[k][1] }}</button>
        </div>
        <ul v-if="here.length">
            <li v-for="t in here" :key="t.id">
                <span class="small">{{ describe(t) }}. <span class="soft">{{ Math.round(t.confidence * 100) }}% sure</span></span>
                <span class="row pair">
                    <button type="button" class="button" :aria-label="`Write: ${describe(t)}`" @click="session.takeTechnique(t)">Write it</button>
                    <button type="button" class="button quiet" :aria-label="`Not played: ${describe(t)}`" @click="session.declineTechnique(t)">No</button>
                </span>
            </li>
        </ul>
        <p v-else class="small soft">None in bar {{ session.state.bar + 1 }}{{ shown.length ? ": Next goes to one." : "." }}</p>
        <p v-if="hidden.size && all.length > shown.length" class="small soft">{{ count(all.length - shown.length, "suggestion") }} switched off.</p>
    </section>
</template>

<style scoped>
.techniques {
    padding-top: 14px;
    border-top: 1px solid var(--line);
}
h3 {
    font-size: 14px;
    margin: 0;
    flex: 1 1 auto;
}
.switches {
    flex-wrap: wrap;
    gap: 6px;
}
.switches .chip[aria-pressed="false"] {
    opacity: 0.5;
    text-decoration: line-through;
}
li {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 8px 0;
    border-top: 1px solid var(--line);
}
.pair {
    flex: 0 0 auto;
    gap: 10px;
}
.quiet {
    padding: 0;
}
</style>
