<script setup lang="ts">
import { computed, ref } from "vue";
import { api, type Doubt, type Kinds, type LineupValue, type Song } from "../api.ts";
import { clock, colorOf } from "../common.ts";
import AnswerBar from "../components/AnswerBar.vue";
import PlayButton from "../components/PlayButton.vue";
import StemWave from "../components/StemWave.vue";
import { usePlayer } from "../playback/key.ts";
import { useSolo } from "../playback/solo.ts";
import { useQuestion } from "./useQuestion.ts";

interface Ask {
    text: string;
    options: { name: string; on: boolean; pick: () => void }[];
}

const props = defineProps<{ song: Song }>();
const emit = defineEmits<{ answered: [] }>();
const player = usePlayer();
const solo = useSolo(player);
const q = useQuestion<LineupValue>(props.song, "lineup", () => emit("answered"));
const { question, value, view, error, busy, changed, consequences } = q;
const kinds = ref<Kinds["kinds"]>([]);
const adding = ref("");
/** The name being typed, which must not go back to the old one when something else on the page moves. */
const typing = ref<{ id: string; name: string } | null>(null);
void api.kinds().then((k) => (kinds.value = k.kinds));

const kindOf = (id: string) => kinds.value.find((k) => k.id === id);
const nameOf = (id: string) => kindOf(id)?.name ?? id;
const stem = (id?: string) => props.song.stems?.find((s) => s.id === id);
const doubts = computed(() => question.value?.proposal.uncertain ?? []);
/** Instruments a doubtful one could be instead. */
const swaps = (doubt: Doubt) => (doubt.options ?? []).filter((o) => o.includes("=")).map((o) => o.split("=")[1]);

/** One lane for each instrument, then the stems that were heard but left out. */
const lanes = computed(() => {
    const parts = value.value?.parts ?? [];
    const inside = parts.map((part) => ({ id: part.id, kind: part.kind, part, stem: stem(view.value?.heard?.[part.id]), ask: ask(part) }));
    const used = new Set(inside.map((l) => l.stem?.id));
    const outside = doubts.value
        .filter((d) => kindOf(d.about) && !used.has(kindOf(d.about)!.stem))
        .map((d) => ({ id: d.about, kind: d.about, part: null, stem: stem(kindOf(d.about)!.stem), ask: null }));
    return [...inside, ...outside];
});

/** The question about an instrument, in words for a listener. */
function ask(part: { id: string; kind: string }): Ask | null {
    const doubt = doubts.value.find((d) => d.about === part.id || swaps(d).includes(part.kind));
    if (!doubt) {
        return null;
    }
    const others = swaps(doubt);
    if (others.length) {
        return {
            text: "Everything that is not a band instrument ends up here. Does it sound like one instrument?",
            options: [doubt.about, ...others].map((kind) => ({
                name: kind === "winds" ? "Several winds" : nameOf(kind),
                on: part.kind === kind,
                pick: () => part.kind !== kind && command(`${part.kind}=${kind}`),
            })),
        };
    }
    const echo = part.id === "backing_voice";
    const trace = stem(part.id)?.part_of ? "A solo seems to be apart from the rhythm guitar (experimental). Is it?" : "This may be only a trace of the other instruments.";
    return {
        text: echo ? "This may be a second singer, or only the echo of the first." : trace,
        options: [
            { name: echo ? "Second singer" : "Keep it", on: true, pick: () => {} },
            { name: echo ? "Only echo, remove it" : "Remove it", on: false, pick: () => command(`-${part.id}`) },
        ],
    };
}

const asked = computed(() => lanes.value.filter((l) => l.ask).length);
/** Instruments to add: those not in the lineup, and another guitar. */
const missing = computed(() => kinds.value.filter((k) => k.id === "guitar" || !value.value?.parts.some((p) => p.kind === k.id)));
const another = (k: { id: string; name: string }) => (value.value?.parts.some((p) => p.kind === k.id) ? `Another ${k.name.toLowerCase()}` : k.name);

const command = (text: string) => void q.run(text);
function add(kind: string) {
    adding.value = "";
    if (kind) {
        command(`+${kind}`);
    }
}
function rename(id: string, name: string) {
    typing.value = null;
    void q.change((now) => ({ parts: now.parts.map((p) => (p.id === id ? { ...p, name: name.trim() || nameOf(p.kind) } : p)) }));
}
</script>

<template>
    <main>
        <div class="stack">
            <h2>Who is playing?</h2>
            <p>
                Press play to hear one instrument alone.
                <template v-if="asked">
                    {{ asked === 1 ? "One answer below needs" : `${asked} answers below need` }} your ear; the rest is clear.
                </template>
                <template v-else>All of them were clear. Correct what you hear differently.</template>
            </p>
        </div>
        <ul v-if="value">
            <li v-for="lane in lanes" :key="lane.id">
                <div class="lane">
                    <PlayButton
                        :name="lane.part?.name ?? nameOf(lane.kind)"
                        :color="colorOf(lane.kind)"
                        :on="solo.playing(lane.id)"
                        :busy="!!lane.stem && player.state.loading.includes(lane.stem.id)"
                        :disabled="!lane.stem"
                        @click="solo.toggle(lane.id, [lane.stem!.id])"
                    />
                    <input
                        v-if="lane.part"
                        class="field name"
                        aria-label="Name of the instrument"
                        :value="typing?.id === lane.id ? typing.name : lane.part.name"
                        maxlength="40"
                        @blur="typing = null"
                        @input="typing = { id: lane.id, name: ($event.target as HTMLInputElement).value }"
                        @change="rename(lane.id, ($event.target as HTMLInputElement).value)"
                    />
                    <span v-else class="name">{{ nameOf(lane.kind) }}</span>
                    <div class="sound" :class="{ out: !lane.part }">
                        <StemWave
                            v-if="lane.stem"
                            :song="song.id"
                            :stem="lane.stem.id"
                            :name="lane.part?.name ?? nameOf(lane.kind)"
                            :chosen="solo.current.value === lane.id"
                            :color="colorOf(lane.kind)"
                            @play="solo.playFrom(lane.id, [lane.stem.id], $event)"
                        />
                    </div>
                    <span class="mono soft heard">{{ lane.stem ? `${clock(lane.stem.seconds)} heard` : "not heard" }}</span>
                    <button
                        v-if="lane.part"
                        type="button"
                        class="button quiet"
                        :aria-label="`Remove ${lane.part.name}`"
                        @click="command(`-${lane.id}`)"
                    >
                        Remove
                    </button>
                    <button v-else type="button" class="button" :aria-label="`Add ${nameOf(lane.kind)}`" @click="add(lane.kind)">Add</button>
                </div>
                <div v-if="lane.ask" class="ask">
                    <span>{{ lane.ask.text }}</span>
                    <div class="row">
                        <button v-for="o in lane.ask.options" :key="o.name" type="button" class="button" :aria-pressed="o.on" @click="o.pick">
                            {{ o.name }}
                        </button>
                    </div>
                </div>
            </li>
        </ul>
        <label class="row">
            <span>Add another instrument</span>
            <select v-model="adding" class="field" @change="add(adding)">
                <option value="">Choose</option>
                <option v-for="k in missing" :key="k.id" :value="k.id">{{ another(k) }}</option>
            </select>
        </label>
        <p v-if="player.state.error" role="alert">{{ player.state.error }}</p>
    </main>
    <AnswerBar
        :song="song"
        checkpoint="lineup"
        label="Confirm the lineup"
        text="You can change this later. Only the steps that depend on it run again."
        :error="error"
        :busy="busy || !question"
        :confirmed="question?.confirmed ?? false"
        :changed="changed"
        :consequences="consequences"
        @confirm="q.confirm"
        @save="q.save"
        @close="consequences = null"
    />
</template>

<style scoped>
ul {
    border-bottom: 1px solid var(--line);
}
li {
    padding: 14px 0;
    border-top: 1px solid var(--line);
    display: flex;
    flex-direction: column;
    gap: 12px;
}
.lane {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 14px;
}
.name {
    width: 160px;
    flex: none;
    font-weight: 600;
}
span.name {
    padding-left: 10px;
    color: var(--soft);
}
.sound {
    flex: 1 1 320px;
    min-width: 0;
}
.sound.out {
    opacity: 0.5;
}
.heard {
    width: 92px;
    text-align: right;
}
.lane .button {
    width: 86px;
}
.ask {
    margin-left: 54px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px 20px;
    padding: 12px 14px;
    border-radius: 6px;
    border: 1px dashed var(--doubt);
    color: var(--bright);
}
.ask > span {
    flex: 1 1 300px;
}
</style>
