<script setup lang="ts">
/** Doubtful notes one by one, and what was heard in this bar but not written. */
import { computed, ref, watch } from "vue";
import type { Mark, Suggestion } from "../api.ts";
import { count } from "../common.ts";
import { beatName, noteName } from "../review/notes.ts";
import type { Session } from "../review/session.ts";
import TechniqueList from "./TechniqueList.vue";
import { heardText, placeText } from "./words.ts";

const props = defineProps<{ session: Session; passes: number; techniquesMissing: boolean; looking: boolean }>();
const emit = defineEmits<{ hear: []; look: [] }>();

const here = computed(() => props.session.state.tracks[props.session.state.track]);
const marks = computed(() => (props.session.state.revision < 0 ? [] : props.session.marksHere()));
const mark = computed(() => marks.value.find((m) => m.id === props.session.state.selected) ?? null);
const note = computed(() => (props.session.state.revision >= 0 && mark.value ? props.session.noteOf(mark.value) : null));
const named = (m: Mark) => noteName(m.pitch, here.value.percussion, false);
const question = computed(() => {
    const name = mark.value && named(mark.value);
    if (here.value.percussion) {
        return `Is there a ${name?.toLowerCase()} here?`;
    }
    return `Is there ${/^[AEF]/.test(name ?? "") ? "an" : "a"} ${name} here?`;
});
/** Parts that can take this note. */
const others = computed(() =>
    here.value.percussion ? [] : props.session.state.tracks.map((t, index) => ({ ...t, index })).filter((t) => !t.percussion && t.index !== props.session.state.track),
);

function give(e: Event) {
    const select = e.target as HTMLSelectElement;
    const target = Number(select.value);
    select.value = "";
    if (mark.value && note.value) {
        props.session.give([note.value], target, mark.value);
    }
}

// --- left out ---

const all = ref(false);
watch(
    () => [props.session.state.bar, props.session.state.track],
    () => (all.value = false),
);
const moments = computed(() => (props.session.state.revision < 0 ? [] : props.session.candidatesIn(props.session.state.bar)));
const shown = computed(() => (all.value ? moments.value : moments.value.slice(0, 3)));
// --- repeated bars ---

const suggestions = computed(() => (props.session.state.revision < 0 ? [] : props.session.suggestionsIn(props.session.state.bar)));
/** On songs with known notes these were right two times in three; the others rarely, because musicians vary. */
const likely = computed(() => suggestions.value.filter((s) => s.elsewhere));
const unlikely = computed(() => suggestions.value.filter((s) => !s.elsewhere));
const showUnlikely = ref(false);
const listed = computed(() => (showUnlikely.value ? [...likely.value, ...unlikely.value] : likely.value));
const partName = (id: string) => props.session.score.tracks[props.session.trackIndex(id)]?.name ?? id;
const pitchName = (pitch: number) => noteName(pitch, false);
function barList(s: Suggestion): string {
    const numbers = s.bars.map((b) => b + 1);
    return numbers.length > 4 ? `${numbers.slice(0, 3).join(", ")} and ${numbers.length - 3} more` : numbers.join(", ").replace(/, (\d+)$/, " and $1");
}

const denominator = computed(() => props.session.score.masterBars[props.session.state.bar]?.timeSignatureDenominator ?? 4);
</script>

<template>
    <div class="check">
        <div class="row steps">
            <span class="small">
                {{ here.name }}: <strong>{{ marks.length }}</strong> to check
            </span>
            <button type="button" class="button" :disabled="!marks.length" @click="session.step(-1)">Previous</button>
            <button type="button" class="button" :disabled="!marks.length" @click="session.step(1)">Next</button>
        </div>

        <section v-if="mark && note" class="stack">
            <h2>{{ question }}</h2>
            <p class="small">{{ placeText(session.state.bar, mark.tick, denominator, note) }}. {{ heardText(mark.heard, passes) }}</p>
            <div class="answers">
                <button type="button" class="button primary" @click="session.accept(mark)">Yes, keep it</button>
                <button type="button" class="button" @click="session.reject(mark)">No, remove it</button>
                <select v-if="others.length" class="button" aria-label="Give this note to another part" @change="give">
                    <option value="" selected>Give it to…</option>
                    <option v-for="t in others" :key="t.id" :value="t.index">{{ t.name }}</option>
                </select>
                <button v-if="here.strings" type="button" class="button" @click="session.changePosition(note)">Another string</button>
            </div>
            <div><button type="button" class="button quiet hear" @click="emit('hear')">Hear this bar again and again</button></div>
        </section>
        <p v-else-if="marks.length" class="small">
            The computer was not sure about these notes. Step through them with Next: playback moves along, so you can decide by ear.
        </p>
        <p v-else class="small">Nothing left to check in this part.</p>

        <TechniqueList :session="session" :missing="techniquesMissing" :looking="looking" @look="emit('look')" />

        <section v-if="suggestions.length" class="left" aria-label="Suggestions from repeated bars">
            <h3>This bar repeats others</h3>
            <ul class="stacked">
                <li v-for="s in listed" :key="s.id">
                    <span class="small">
                        At beat {{ beatName(s.tick, denominator) }}, bars {{ barList(s) }} have <strong class="mono">{{ pitchName(s.pitch) }}</strong
                        >{{
                            s.elsewhere
                                ? `; here it is written in ${partName(s.elsewhere.track)}`
                                : s.was === null
                                  ? "; this bar has nothing"
                                  : `; this bar has ${pitchName(s.was)}`
                        }}. {{ s.support }} of {{ s.of }} alike bars.
                    </span>
                    <span class="row pair">
                        <button type="button" class="button" @click="session.takeSuggestion(s)">
                            {{ s.elsewhere ? "Move it here:" : s.was === null ? "Add" : "Change to" }} {{ pitchName(s.pitch) }}
                        </button>
                        <button type="button" class="button quiet" :aria-label="`Keep bar ${session.state.bar + 1} as it is at beat ${beatName(s.tick, denominator)}`" @click="session.declineSuggestion(s)">
                            Keep as is
                        </button>
                    </span>
                </li>
            </ul>
            <div v-if="unlikely.length" class="stack">
                <p v-if="showUnlikely" class="small soft">
                    These are usually real variations. On songs with known notes, only one missing note in seven and one different note in twenty were
                    mistakes. Listen before you take one.
                </p>
                <div>
                    <button type="button" class="button quiet" :aria-expanded="showUnlikely" @click="showUnlikely = !showUnlikely">
                        {{ showUnlikely ? "Hide" : "Show" }} {{ unlikely.length }} {{ unlikely.length === 1 ? "difference" : "differences" }} that may be on purpose
                    </button>
                </div>
            </div>
        </section>

        <section v-if="moments.length" class="left">
            <h3>Heard in bar {{ session.state.bar + 1 }} but left out</h3>
            <ul>
                <li v-for="group in shown" :key="group[0].tick">
                    <div>
                        <div class="row notes">
                            <button
                                v-for="c in group"
                                :key="c.id"
                                type="button"
                                class="note mono"
                                :title="`Add only ${noteName(c.pitch, here.percussion)}`"
                                :aria-label="`Add ${noteName(c.pitch, here.percussion)} at beat ${beatName(c.tick, denominator)}`"
                                @click="session.add([c])"
                            >
                                {{ noteName(c.pitch, here.percussion) }}
                            </button>
                        </div>
                        <span class="small soft">
                            beat {{ beatName(group[0].tick, denominator) }}, {{ count(Math.max(...group.map((c) => c.heard.length)), "pass", "passes") }} of {{ passes }}{{
                                group.some((c) => c.unplayable) ? ", hard to play together" : ""
                            }}
                        </span>
                    </div>
                    <button
                        type="button"
                        class="button"
                        :aria-label="`Add ${group.map((c) => noteName(c.pitch, here.percussion)).join(', ')} at beat ${beatName(group[0].tick, denominator)}`"
                        @click="session.add(group)"
                    >
                        {{ group.length > 1 ? "Add all" : "Add" }}
                    </button>
                </li>
            </ul>
            <button v-if="moments.length > shown.length" type="button" class="button quiet" @click="all = true">Show all {{ moments.length }} moments</button>
        </section>
    </div>
</template>

<style scoped>
.check {
    display: flex;
    flex-direction: column;
    gap: 18px;
}
.steps span {
    flex: 1 1 auto;
}
h2 {
    font-size: 22px;
}
.answers {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
}
.hear {
    padding: 0;
}
h3 {
    font-size: 14px;
    color: var(--soft);
    margin-bottom: 6px;
}
li {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 8px 0;
    border-top: 1px solid var(--line);
}
.stacked li {
    flex-direction: column;
    align-items: flex-start;
}
.notes {
    gap: 4px;
}
.note {
    min-width: 32px;
    min-height: 28px;
    padding: 0 6px;
    border: 1px solid var(--line);
    border-radius: 4px;
    background: transparent;
    cursor: pointer;
}
.note:hover {
    border-color: var(--soft);
}
.left .quiet {
    padding: 0;
}
.pair {
    flex: 0 0 auto;
    gap: 10px;
}
</style>
