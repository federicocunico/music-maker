<script setup lang="ts">
import { computed, reactive, ref, shallowRef, watch } from "vue";
import { api, type Doubt, type Kinds, type Operation, type PartsValue, type Song } from "../api.ts";
import { clock, colorOf, count } from "../common.ts";
import AnswerBar from "../components/AnswerBar.vue";
import PlayButton from "../components/PlayButton.vue";
import SongStrip from "../components/SongStrip.vue";
import WaveForm from "../components/WaveForm.vue";
import { usePlayer } from "../playback/key.ts";
import { useSolo } from "../playback/solo.ts";
import { assign, ownerIn } from "./assignment.ts";
import { useQuestion } from "./useQuestion.ts";

const props = defineProps<{ song: Song }>();
const emit = defineEmits<{ answered: [] }>();
const player = usePlayer();
const solo = useSolo(player);
const q = useQuestion<PartsValue>(props.song, "parts", () => emit("answered"));
const { question, value, view, error, busy, changed, consequences } = q;
const kinds = shallowRef<Kinds | null>(null);
void api.kinds().then((k) => (kinds.value = k));

const barTimes = computed(() => question.value?.barTimes ?? []);
const doubts = computed(() => question.value?.proposal.uncertain ?? []);
const ranged = computed(() => doubts.value.filter((d) => d.about === "instrument"));
const selected = ref(0);
const seen = reactive(new Set<number>());
const current = computed<Doubt | undefined>(() => doubts.value[selected.value]);
watch(doubts, () => (selected.value = Math.max(0, doubts.value.findIndex((d) => d.about === "instrument"))), { once: true });

const partOf = (id?: string) => value.value?.parts.find((p) => p.id === id);
const name = (id?: string) => partOf(id)?.name ?? id ?? "";
const stemOf = (id: string) => kinds.value?.kinds.find((k) => k.id === partOf(id)?.kind)?.stem ?? "mix";
const bars = ([first, last]: [number, number]) => (first === last ? `Bar ${first}` : `Bars ${first} to ${last}`);

function title(d: Doubt): string {
    return d.about === "instrument" || d.about === "doubled" ? bars(d.bars!) : d.about === "tuning" ? `${name(d.part)} tuning` : name(d.part);
}
function summary(d: Doubt): string {
    if (d.about === "doubled") {
        return `Both ${d.parts!.map((p) => name(p).toLowerCase()).join(" and ")}?`;
    }
    if (d.about === "instrument") {
        return `${count(d.notes!, "note")}: ${d.options!.map((o) => name(o).toLowerCase()).join(" or ")}`;
    }
    return d.about === "tuning" ? "Notes below the usual lowest string" : "No notes found: remove it?";
}

function choose(index: number) {
    seen.add(selected.value);
    player.pause();
    player.setLoop(null);
    barByBar.value = false;
    selected.value = index;
}
const next = () => choose((selected.value + 1) % doubts.value.length);

// --- listening to a range of bars ---

const BOTH = "both";
/** Volume of each part, 0 to 100, kept from one question to the next. */
const volume = reactive<Record<string, number>>({});
const level = (part: string) => volume[part] ?? 100;
const partsOf = (id: string) => (id === BOTH ? (current.value?.options ?? []) : [id]);
function soundsOf(id: string): Record<string, number> {
    const sounds: Record<string, number> = {};
    for (const part of partsOf(id)) {
        const stem = stemOf(part);
        sounds[stem] = Math.max(sounds[stem] ?? 0, level(part) / 100);
    }
    return sounds;
}
const listening = (id: string) => solo.playing(id);
const listen = (id: string) => solo.toggle(id, soundsOf(id), current.value!.from, current.value!.to);
/** What a click on the picture plays: what is playing now if it is about this question, otherwise `fallback`. */
function playAt(fallback: string, seconds: number) {
    const d = current.value!;
    const now = solo.current.value;
    const id = now && player.state.playing && (now === BOTH || d.options!.includes(now)) ? now : fallback;
    solo.playFrom(id, soundsOf(id), seconds, d.from, d.to);
}
watch(volume, () => {
    const now = solo.current.value;
    if (now && player.state.playing && (now === BOTH || current.value?.options?.includes(now))) {
        solo.remix(soundsOf(now));
    }
});
const position = computed(() => {
    const d = current.value;
    const at = player.state.position;
    return d && at >= d.from! && at < d.to! ? at : d?.from ?? 0;
});

// --- who plays a range of bars ---

const barByBar = ref(false);
const inside = computed(() => {
    const d = current.value;
    if (d?.about !== "instrument" || !question.value?.notes) {
        return [];
    }
    const owners = view.value?.owners ?? [];
    return question.value.notes
        .map((n, i) => ({ ...n, owner: owners[i] }))
        .filter((n) => n.on >= d.from! - 0.001 && n.on < d.to! && d.options!.includes(n.owner ?? ""));
});
const unsure = computed(() => inside.value.filter((n) => n.second !== null && current.value!.options!.includes(n.second)));
/** "57 now in guitar, 58 now in winds", with the names that the user gave. */
const suggestion = (reason: string) =>
    reason.match(/\((.*)\)/)?.[1].replace(/ in ([^ ,]+)(?=,|$)/g, (_, id) => ` in ${name(id).toLowerCase()}`);
const now = (part: string, list = unsure.value) => list.filter((n) => n.owner === part).length;

function give(owner: string | null, bar?: number) {
    const d = current.value!;
    const range = bar === undefined ? { start: d.from!, end: d.to! } : { start: barTimes.value[bar - 1], end: barTimes.value[bar] };
    void q.change((now) => ({ ...now, operations: assign(now.operations, d.options as [string, string], range, owner) }));
}
const owner = (bar?: number) => {
    const d = current.value!;
    const range = bar === undefined ? { start: d.from!, end: d.to! } : { start: barTimes.value[bar - 1], end: barTimes.value[bar] };
    return ownerIn(value.value!.operations, d.options as [string, string], range);
};
const inBar = (bar: number) => unsure.value.filter((n) => n.on >= barTimes.value[bar - 1] && n.on < barTimes.value[bar]);
const barList = computed(() => {
    const [first, last] = current.value?.bars ?? [1, 0];
    return Array.from({ length: last - first + 1 }, (_, i) => first + i).filter((b) => inBar(b).length);
});

const roll = computed(() => {
    const d = current.value;
    const pitches = inside.value.map((n) => n.pitch);
    const [low, high] = [Math.min(...pitches) - 1, Math.max(...pitches) + 2];
    const x = (t: number) => (1000 * (t - d!.from!)) / (d!.to! - d!.from!);
    const paths = (d?.options ?? []).map((part) => ({
        part,
        path: inside.value
            .filter((n) => n.owner === part)
            .map((n) => {
                const width = Math.max(2, x(Math.min(n.off, d!.to!)) - x(n.on) - 1);
                return `M${x(n.on).toFixed(1)} ${(high - n.pitch) * 4}h${width.toFixed(1)}v3h${(-width).toFixed(1)}z`;
            })
            .join(""),
    }));
    return { height: Math.max(1, (high - low) * 4), paths };
});
const rollBars = computed(() => {
    const [first, last] = current.value?.bars ?? [1, 0];
    const step = last - first > 12 ? 2 : 1;
    const d = current.value!;
    return Array.from({ length: last - first + 1 }, (_, i) => first + i)
        .filter((b) => (b - first) % step === 0)
        .map((b) => ({ bar: b, left: `${(100 * (barTimes.value[b - 1] - d.from!)) / (d.to! - d.from!)}%` }));
});

// --- tuning, empty parts, and moving notes by hand ---

const tunings = computed(() => {
    const kind = partOf(current.value?.part)?.kind;
    return (kinds.value?.tunings ?? []).filter((t) => t.kind === kind);
});
const TUNING_NAMES: Record<string, string> = {
    "guitar-standard": "Standard",
    "guitar-drop-d": "Drop D",
    "guitar-half-step-down": "Half step down",
    "guitar-d-standard": "Whole step down",
    "guitar-drop-c": "Drop C",
    "guitar-7-string": "7 strings",
    "bass-standard": "4 strings",
    "bass-drop-d": "4 strings, low D",
    "bass-5-string": "5 strings, low B",
};
const tune = (tuning: string) => void q.run(`tuning ${current.value!.part} ${tuning}`);

const removed = (part?: string) => value.value?.operations.some((o) => o.op === "remove" && o.part === part) ?? false;
function setRemoved(part: string, gone: boolean) {
    void q.change((now) => {
        const operations: Operation[] = now.operations.filter((o) => o.op !== "remove" || o.part !== part);
        return { ...now, operations: gone ? [...operations, { op: "remove", part }] : operations };
    });
}

const pitched = computed(() => (value.value?.parts ?? []).filter((p) => p.kind !== "drums"));
const hand = reactive({ from: "", to: "", first: 1, last: 1 });
watch(pitched, (p) => {
    hand.from ||= p[0]?.id ?? "";
    hand.to ||= p[1]?.id ?? "";
});
const byHand = computed(() =>
    (value.value?.operations ?? []).filter((o) => (o.op === "reassign" && !o.doubtful) || o.op === "swap" || o.op === "copy" || o.op === "merge"),
);
const barAt = (time: number) => Math.max(1, barTimes.value.findIndex((t) => t > time + 0.01));
const handBars = () => `${hand.first}-${Math.max(hand.first, hand.last)}`;
const moveByHand = () => q.run(`move ${hand.from} ${hand.to} ${handBars()}`);
const swapByHand = () => q.run(`swap ${hand.from} ${hand.to} ${handBars()}`);
const mergeByHand = () => q.run(`merge ${hand.from} ${hand.to}`);

// --- guitars playing the same notes ---

const isCopy = (o: Operation, d: Doubt) => o.op === "copy" && o.part === d.parts![0] && o.to === d.parts![1] && o.start === d.from && o.end === d.to;
const doubled = computed(() => !!current.value?.parts && (value.value?.operations.some((o) => isCopy(o, current.value!)) ?? false));
function setDoubled(both: boolean) {
    const d = current.value!;
    void q.change((now) => {
        const operations = now.operations.filter((o) => !isCopy(o, d));
        const copy: Operation = { op: "copy", part: d.parts![0], to: d.parts![1], start: d.from!, end: d.to! };
        return { ...now, operations: both ? [...operations, copy] : operations };
    });
}
function undoMove(o: Operation) {
    const same = JSON.stringify(o);
    void q.change((now) => ({ ...now, operations: now.operations.filter((x) => JSON.stringify(x) !== same) }));
}
</script>

<template>
    <main v-if="question && value">
        <SongStrip
            :song="song.id"
            :duration="song.duration"
            :bar-times="barTimes"
            :position="player.state.position"
            :ranges="ranged.map((d) => ({ start: d.from!, end: d.to!, name: bars(d.bars!), active: d === current }))"
            @pick="choose(doubts.indexOf(ranged[$event]))"
        />
        <div class="columns">
            <aside class="stack">
                <h3>{{ doubts.length ? "Questions" : "No questions" }}</h3>
                <ul>
                    <li v-for="(d, i) in doubts" :key="i">
                        <button type="button" class="choice item" :aria-pressed="i === selected" @click="choose(i)">
                            <span><strong>{{ title(d) }}</strong>{{ summary(d) }}</span>
                            <svg v-if="seen.has(i)" width="14" height="14" viewBox="0 0 14 14" role="img" aria-label="Seen">
                                <path d="M2 7l3.5 3.5L12 3.5" fill="none" stroke="currentColor" stroke-width="2" />
                            </svg>
                        </button>
                    </li>
                </ul>
            </aside>
            <section class="question">
                <template v-if="current?.about === 'instrument'">
                    <div class="stack">
                        <h2>{{ bars(current.bars!) }}: who plays these {{ count(current.notes!, "note") }}?</h2>
                        <p>
                            They fit both {{ current.options!.map((o) => name(o).toLowerCase()).join(" and ") }}. Listen to both, then choose. Only
                            the instrument changes, never the notes.
                        </p>
                    </div>
                    <div class="stack">
                        <div v-for="part in current.options" :key="part" class="lane">
                            <PlayButton
                                :name="`${name(part)}, ${bars(current.bars!)}`"
                                :color="colorOf(partOf(part)?.kind ?? '')"
                                :on="listening(part)"
                                :busy="player.state.loading.includes(stemOf(part))"
                                @click="listen(part)"
                            />
                            <div class="name">
                                {{ name(part) }}
                                <input
                                    type="range"
                                    min="0"
                                    max="100"
                                    :value="level(part)"
                                    @input="volume[part] = Number(($event.target as HTMLInputElement).value)"
                                    :aria-label="`Volume of ${name(part)}`"
                                    :style="{ accentColor: colorOf(partOf(part)?.kind ?? '') }"
                                />
                            </div>
                            <div class="sound">
                                <WaveForm
                                    :song="song.id"
                                    :stem="stemOf(part)"
                                    :color="colorOf(partOf(part)?.kind ?? '')"
                                    :height="48"
                                    :start="current.from"
                                    :end="current.to"
                                    :top="0.5"
                                />
                                <div
                                    v-if="player.state.position >= current.from! && player.state.position < current.to!"
                                    class="head"
                                    :style="{ left: `${(100 * (player.state.position - current.from!)) / (current.to! - current.from!)}%` }"
                                />
                                <input
                                    type="range"
                                    class="seek"
                                    :min="current.from"
                                    :max="current.to"
                                    step="0.05"
                                    :value="position"
                                    :aria-label="`Play ${name(part)} from`"
                                    :aria-valuetext="clock(position)"
                                    @input="playAt(part, Number(($event.target as HTMLInputElement).value))"
                                />
                            </div>
                        </div>
                        <div class="lane">
                            <PlayButton :name="`both, ${bars(current.bars!)}`" :on="listening(BOTH)" @click="listen(BOTH)" />
                            <div class="name">Both together</div>
                            <p class="small hint">Click a waveform or the notes to play from there.</p>
                        </div>
                        <div class="lane">
                            <div class="name legend small">
                                <strong>Notes now</strong>
                                <span v-for="part in current.options" :key="part" :style="{ color: colorOf(partOf(part)?.kind ?? '') }">
                                    {{ name(part) }}
                                </span>
                            </div>
                            <div class="sound roll">
                                <span v-for="b in rollBars" :key="b.bar" class="bar" :style="{ left: b.left }">{{ b.bar }}</span>
                                <svg
                                    role="img"
                                    :aria-label="`Notes in ${bars(current.bars!)}`"
                                    :viewBox="`0 0 1000 ${roll.height}`"
                                    preserveAspectRatio="none"
                                >
                                    <path v-for="p in roll.paths" :key="p.part" :d="p.path" :fill="colorOf(partOf(p.part)?.kind ?? '')" />
                                </svg>
                                <div
                                    v-if="player.state.position >= current.from! && player.state.position < current.to!"
                                    class="head"
                                    :style="{ left: `${(100 * (player.state.position - current.from!)) / (current.to! - current.from!)}%` }"
                                />
                                <input
                                    type="range"
                                    class="seek"
                                    :min="current.from"
                                    :max="current.to"
                                    step="0.05"
                                    :value="position"
                                    aria-label="Play the notes from"
                                    :aria-valuetext="clock(position)"
                                    @input="playAt(BOTH, Number(($event.target as HTMLInputElement).value))"
                                />
                            </div>
                        </div>
                    </div>
                    <div class="row choices">
                        <button type="button" class="choice" :aria-pressed="owner() === null" @click="give(null)">
                            <strong>Keep the suggestion</strong>{{ suggestion(current.reason) }}
                        </button>
                        <button
                            v-for="part in current.options"
                            :key="part"
                            type="button"
                            class="choice"
                            :aria-pressed="owner() === part"
                            @click="give(part)"
                        >
                            <strong>All {{ name(part).toLowerCase() }}</strong>{{ now(part) }} of {{ unsure.length }} are there now
                        </button>
                    </div>
                    <table v-if="barByBar">
                        <caption class="hidden">Who plays the doubtful notes of each bar</caption>
                        <tbody>
                            <tr v-for="b in barList" :key="b">
                                <th scope="row" class="mono">Bar {{ b }}</th>
                                <td class="small">{{ count(inBar(b).length, "note") }}</td>
                                <td class="row">
                                    <button
                                        type="button"
                                        class="button"
                                        :aria-label="`Play bar ${b}`"
                                        @click="(player.setLoop({ start: barTimes[b - 1], end: barTimes[b] }), player.mix({ mix: 1 }), player.play())"
                                    >
                                        Play
                                    </button>
                                    <button type="button" class="button" :aria-pressed="owner(b) === null" @click="give(null, b)">Suggestion</button>
                                    <button
                                        v-for="part in current.options"
                                        :key="part"
                                        type="button"
                                        class="button"
                                        :aria-pressed="owner(b) === part"
                                        @click="give(part, b)"
                                    >
                                        {{ name(part) }}
                                    </button>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </template>
                <template v-else-if="current?.about === 'doubled'">
                    <h2>Do both guitars play {{ bars(current.bars!).toLowerCase() }}?</h2>
                    <p>
                        {{ current.reason }} If they do, the notes are written in both parts; otherwise they stay in
                        {{ name(current.parts![0]).toLowerCase() }}. The notes stay the same.
                    </p>
                    <div class="row">
                        <PlayButton
                            name="the guitars"
                            :on="solo.playing('doubled')"
                            @click="solo.toggle('doubled', [stemOf(current.parts![0])], current.from!, current.to!)"
                        />
                        <button type="button" class="button" :aria-pressed="!doubled" @click="setDoubled(false)">
                            Only {{ name(current.parts![0]).toLowerCase() }}
                        </button>
                        <button type="button" class="button" :aria-pressed="doubled" @click="setDoubled(true)">
                            Both guitars
                        </button>
                    </div>
                </template>
                <template v-else-if="current?.about === 'tuning'">
                    <h2>How is the {{ name(current.part).toLowerCase() }} tuned?</h2>
                    <p>{{ current.reason }} The tuning decides on which strings the notes are written; the notes stay the same.</p>
                    <div class="row">
                        <button
                            v-for="t in tunings"
                            :key="t.name"
                            type="button"
                            class="button"
                            :aria-pressed="partOf(current.part)?.tuning === t.name"
                            @click="tune(t.name)"
                        >
                            {{ TUNING_NAMES[t.name] ?? t.name }}
                        </button>
                    </div>
                </template>
                <template v-else-if="current">
                    <h2>Does {{ name(current.part).toLowerCase() }} play in this song?</h2>
                    <p>{{ current.reason }}</p>
                    <div class="row">
                        <PlayButton
                            :name="name(current.part)"
                            :on="solo.playing(current.part!)"
                            @click="solo.toggle(current.part!, [stemOf(current.part!)], 0)"
                        />
                        <button type="button" class="button" :aria-pressed="!removed(current.part)" @click="setRemoved(current.part!, false)">
                            Keep the empty track
                        </button>
                        <button type="button" class="button" :aria-pressed="removed(current.part)" @click="setRemoved(current.part!, true)">
                            Remove the track
                        </button>
                    </div>
                </template>
                <template v-else>
                    <h2>Every note has a clear owner</h2>
                    <p>You can still move notes between instruments below, or write the tab now.</p>
                </template>
                <div v-if="current" class="row">
                    <button v-if="doubts.length > 1" type="button" class="button primary" @click="next">Next question</button>
                    <button
                        v-if="current.about === 'instrument' && barList.length > 1"
                        type="button"
                        class="button"
                        :aria-pressed="barByBar"
                        @click="barByBar = !barByBar"
                    >
                        Choose bar by bar
                    </button>
                </div>
                <details v-if="pitched.length > 1">
                    <summary>Move, swap or merge parts</summary>
                    <form class="row" @submit.prevent="moveByHand">
                        <label>From <select v-model="hand.from" class="field"><option v-for="p in pitched" :key="p.id" :value="p.id">{{ p.name }}</option></select></label>
                        <label>to <select v-model="hand.to" class="field"><option v-for="p in pitched" :key="p.id" :value="p.id">{{ p.name }}</option></select></label>
                        <label>bars <input v-model.number="hand.first" class="field" type="number" min="1" :max="barTimes.length - 1" aria-label="First bar" /></label>
                        <label>to <input v-model.number="hand.last" class="field" type="number" min="1" :max="barTimes.length - 1" aria-label="Last bar" /></label>
                        <button type="submit" class="button" :disabled="hand.from === hand.to">Move</button>
                        <button type="button" class="button" :disabled="hand.from === hand.to" @click="swapByHand">Swap</button>
                        <button type="button" class="button" :disabled="hand.from === hand.to" @click="mergeByHand">Merge the whole part</button>
                    </form>
                    <ul class="stack">
                        <li v-for="o in byHand" :key="`${o.part}${o.to}${o.start}${o.end}`" class="row small">
                            <template v-if="o.op === 'merge'">All of {{ name(o.part) }} into {{ name(o.to) }}</template>
                            <template v-else>
                                {{ o.op === "swap" ? `${name(o.part)} and ${name(o.to)} swapped` : o.op === "copy" ? `${name(o.part)} also in ${name(o.to)}` : `${name(o.part)} to ${name(o.to)}` }},
                                {{ bars([barAt(o.start!), barAt(o.end!) - 1]).toLowerCase() }}
                            </template>
                            <button type="button" class="button quiet" @click="undoMove(o)">Undo</button>
                        </li>
                    </ul>
                </details>
            </section>
        </div>
        <p v-if="player.state.error" role="alert">{{ player.state.error }}</p>
    </main>
    <AnswerBar
        :song="song"
        checkpoint="parts"
        label="Write the tab"
        text="Questions you skip keep the suggestion."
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
.columns {
    display: flex;
    flex-wrap: wrap;
    gap: 32px;
}
aside {
    flex: 1 1 270px;
}
.item {
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}
.item:not([aria-pressed="true"]) {
    background: transparent;
    border-color: transparent;
}
.item svg {
    color: var(--good);
    flex: none;
}
.question {
    flex: 999 1 560px;
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 22px;
}
.lane {
    display: flex;
    align-items: center;
    gap: 14px;
}
.name {
    width: 132px;
    flex: none;
    color: var(--bright);
    display: flex;
    flex-direction: column;
    gap: 6px;
}
.name input {
    width: 100%;
    margin: 0;
}
.hint {
    margin: 0;
    color: var(--soft);
}
.legend {
    margin-left: 54px;
    width: 132px;
    align-self: flex-start;
    display: flex;
    flex-direction: column;
    gap: 6px;
}
.sound {
    position: relative;
    flex: 1 1 auto;
    min-width: 0;
}
.head {
    position: absolute;
    top: 0;
    bottom: 0;
    width: 2px;
    margin-left: -1px;
    background: var(--bright);
    pointer-events: none;
    z-index: 1;
}
.seek {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    margin: 0;
    opacity: 0;
    cursor: pointer;
    z-index: 2;
}
.sound:has(.seek:focus-visible) {
    outline: 2px solid var(--link);
    outline-offset: 2px;
}
.roll {
    position: relative;
    background: var(--card);
    border-radius: 4px;
    padding: 20px 0 6px;
}
.roll svg {
    position: relative;
    display: block;
    width: 100%;
    height: 170px;
}
.roll .bar {
    position: absolute;
    top: 0;
    bottom: 0;
    padding-left: 4px;
    border-left: 1px solid var(--line);
    font: 12px/1.5 var(--mono);
    color: var(--soft);
}
.choices {
    align-items: stretch;
}
table {
    border-collapse: collapse;
}
tr {
    border-top: 1px solid var(--line);
}
th,
td {
    padding: 6px 16px 6px 0;
    text-align: left;
    font-weight: 400;
}
summary {
    cursor: pointer;
    color: var(--link);
}
details form {
    margin: 14px 0;
}
details input {
    width: 76px;
}
</style>
