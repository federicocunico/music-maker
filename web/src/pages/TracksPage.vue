<script setup lang="ts">
/** The question about a sheet: which staves are which track, how each is played, and how fast. */
import { computed, nextTick, ref } from "vue";
import { api, type Kinds, type SheetSong, type SheetTrack, type TracksQuestion, type TracksValue } from "../api.ts";
import { stringNames, tuningName } from "../common.ts";
import AnswerBar from "../components/AnswerBar.vue";
import LeaveDialog from "../components/LeaveDialog.vue";
import SheetStrip from "../components/SheetStrip.vue";
import { useLeaving } from "../leaving.ts";
import { broughtBack, colorOfTrack, isDrums, leftOut, partners, readTuning, stavesInWords, stillAssumed, stringsOnPaper } from "./tracks.ts";
import { useQuestion } from "./useQuestion.ts";

/** Points above and below a staff that its colour covers. */
const AROUND = 8;
/** Uncertain lines shown before the user asks for all of them. */
const FEW = 3;

const props = defineProps<{ song: SheetSong }>();
const emit = defineEmits<{ answered: [] }>();
const q = useQuestion<TracksValue, TracksQuestion>(props.song, "tracks", () => emit("answered"));
const { question, value, error, busy, changed, consequences } = q;
const { leaving, leave } = useLeaving(() => changed.value);
const kinds = ref<Kinds>({ kinds: [], tunings: [] });
void api.kinds().then((k) => (kinds.value = k));

const proposal = computed(() => question.value?.proposal ?? null);
const tracks = computed(() => value.value?.tracks ?? []);
const color = (track: SheetTrack) => colorOfTrack(proposal.value!, track);
/** The track that has the focus or the mouse, which stands out in the picture. */
const chosen = ref<string | null>(null);

const picture = computed(() => proposal.value?.picture ?? null);
const bands = computed(() => {
    const { top, bottom, staves } = picture.value!;
    const share = (y: number) => `${(100 * Math.min(Math.max(y - top, 0), bottom - top)) / (bottom - top)}%`;
    return Object.entries(staves).map(([id, [first, last]]) => {
        const track = tracks.value.find((t) => t.staves.includes(id));
        const kind = proposal.value!.staves.find((s) => s.id === id)?.kind;
        return {
            id,
            track: track?.id ?? null,
            name: track?.name ?? "Left out",
            staff: track && track.staves.length > 1 ? (kind === "tab" ? "tab" : "staff") : "",
            color: track ? color(track) : "#8f9db0",
            style: { top: share(first - AROUND), bottom: `calc(100% - ${share(last + AROUND)})` },
        };
    });
});

const assumed = (track: string | null) =>
    (proposal.value?.assumed ?? []).filter((a) => a.track === track && stillAssumed(a, value.value!, proposal.value!.value));
const away = computed(() => (proposal.value && value.value ? leftOut(proposal.value, value.value, kinds.value.tunings) : []));

// --- changes ---

const command = (text: string) => void q.run(text);
/** A field whose text was refused goes back to what is in the answer. */
async function set(e: Event, changes: (text: string, now: TracksValue) => TracksValue, written: () => string) {
    const field = e.target as HTMLInputElement;
    await q.change((now) => changes(field.value.trim(), now));
    field.value = written();
}
/** Leave a track out or bring it back. The button that was pressed goes, so the other one takes the focus. */
const list = ref<HTMLElement>();
async function toggle(id: string, change: Promise<unknown>) {
    await change;
    await nextTick();
    list.value?.querySelector<HTMLElement>(`[data-toggle="${id}"]`)?.focus();
}
const inTrack = (now: TracksValue, id: string, change: Partial<SheetTrack>): TracksValue => ({
    ...now,
    tracks: now.tracks.map((t) => (t.id === id ? { ...t, ...change } : t)),
});
const track = (id: string) => tracks.value.find((t) => t.id === id);

function join(id: string, e: Event) {
    const select = e.target as HTMLSelectElement;
    const other = select.value;
    select.value = "";
    if (other) {
        command(`join ${id} ${other}`);
    }
}

// --- tunings ---

const OTHER = "other";
/** The track whose strings are typed, and what is wrong with them. */
const typing = ref<string | null>(null);
const wrong = ref("");
function tuningsOf(t: SheetTrack) {
    const on = stringsOnPaper(proposal.value!, t);
    return kinds.value.tunings.filter((o) => (on ? o.strings.length === on : o.kind === t.kind));
}
const known = (t: SheetTrack) => tuningsOf(t).some((o) => o.strings.join() === t.strings!.join());
function tune(id: string, e: Event) {
    const select = e.target as HTMLSelectElement;
    const chosen = select.value;
    wrong.value = "";
    typing.value = chosen === OTHER ? id : null;
    if (chosen !== OTHER) {
        void set(e, (text, now) => inTrack(now, id, { strings: text.split(",").map(Number) }), () => track(id)!.strings!.join());
    }
}
async function tuned(t: SheetTrack, e: Event) {
    const strings = readTuning((e.target as HTMLInputElement).value, t.strings!);
    if (!strings) {
        wrong.value = `Write the ${t.strings!.length} strings from the lowest, for example ${stringNames(t.strings!)}.`;
        return;
    }
    wrong.value = "";
    await q.change((now) => inTrack(now, t.id, { strings }));
    typing.value = null;
}

// --- lines that are not certain ---

const all = ref(false);
const unsure = computed(() => question.value?.systems ?? []);
const barsOf = (s: TracksQuestion["systems"][number]) => (s.bars === 1 ? `bar ${s.first + 1}` : `bars ${s.first + 1} to ${s.first + s.bars}`);
</script>

<template>
    <main>
        <div class="stack">
            <h2>Which tracks are these?</h2>
            <p>Each track has its colour on the first line that shows them all. Correct what is wrong, then the tab is written.</p>
            <p v-if="question?.problem" role="alert" class="unsure">{{ question.problem }}</p>
        </div>
        <template v-if="proposal && value && picture">
            <!-- Names and colours are also in the list, which is what a screen reader reads. -->
            <div class="picture" :style="{ '--shape': 595 / (picture.bottom - picture.top) }">
                <SheetStrip :song="song.id" :page="picture.page" :top="picture.top" :bottom="picture.bottom" alt="The first line of the sheet that shows every track" />
                <div v-for="b in bands" :key="b.id" class="band" :class="{ away: !b.track, chosen: b.track && b.track === chosen }" :style="{ ...b.style, '--color': b.color }" aria-hidden="true">
                    <span>{{ b.name }}<small v-if="b.staff">{{ b.staff }}</small></span>
                </div>
            </div>
            <ul ref="list">
                <li
                    v-for="t in tracks"
                    :key="t.id"
                    role="group"
                    :aria-label="t.name"
                    @focusin="chosen = t.id"
                    @focusout="chosen = null"
                    @mouseenter="chosen = t.id"
                    @mouseleave="chosen = null"
                >
                    <div class="lane">
                        <span class="color" :style="{ background: color(t) }" />
                        <label class="name">
                            <span>Name</span>
                            <input
                                class="field"
                                :value="t.name"
                                maxlength="100"
                                @change="set($event, (name, now) => inTrack(now, t.id, { name: name || t.name }), () => track(t.id)!.name)"
                            />
                        </label>
                        <label>
                            <span>Instrument</span>
                            <select v-if="!isDrums(proposal, t)" class="field" :value="t.kind" @change="command(`kind ${t.id} ${($event.target as HTMLSelectElement).value}`)">
                                <option v-for="k in kinds.kinds.filter((k) => k.id !== 'drums')" :key="k.id" :value="k.id">{{ k.name }}</option>
                            </select>
                            <span v-else class="fixed">Drums</span>
                        </label>
                        <template v-if="t.strings">
                            <label class="tuning">
                                <span>Tuning</span>
                                <select class="field" :value="typing === t.id ? OTHER : t.strings.join()" @change="tune(t.id, $event)">
                                    <option v-if="!known(t)" :value="t.strings.join()">{{ stringNames(t.strings) }}</option>
                                    <option v-for="o in tuningsOf(t)" :key="o.name" :value="o.strings.join()">{{ tuningName(o.name) }}</option>
                                    <option :value="OTHER">Other…</option>
                                </select>
                            </label>
                            <label v-if="typing === t.id" class="tuning">
                                <span>From the lowest string</span>
                                <input class="field" :placeholder="stringNames(t.strings)" @change="tuned(t, $event)" />
                            </label>
                            <label class="capo">
                                <span>Capo</span>
                                <input
                                    class="field"
                                    type="number"
                                    min="0"
                                    max="24"
                                    title="Fret of the capo, 0 for none"
                                    :value="t.capo"
                                    @change="set($event, (fret, now) => inTrack(now, t.id, { capo: Number(fret) }), () => String(track(t.id)!.capo))"
                                />
                            </label>
                        </template>
                        <span class="made small soft">{{ stavesInWords(proposal, t) }}</span>
                        <span class="row acts">
                            <select v-if="partners(proposal, value, t).length" class="button" :aria-label="`Join ${t.name} with`" @change="join(t.id, $event)">
                                <option value="" selected>Join with…</option>
                                <option v-for="o in partners(proposal, value, t)" :key="o.id" :value="o.id">{{ o.name }}</option>
                            </select>
                            <button v-if="t.staves.length > 1" type="button" class="button" :aria-label="`Split ${t.name}`" title="Make a track of each staff" @click="command(`split ${t.id}`)">
                                Split
                            </button>
                            <button type="button" class="button quiet" :data-toggle="t.id" :disabled="tracks.length < 2" :aria-label="`Leave out ${t.name}`" @click="toggle(t.id, q.run(`remove ${t.id}`))">
                                Leave out
                            </button>
                        </span>
                    </div>
                    <p v-if="typing === t.id && wrong" role="alert" class="small unsure">{{ wrong }}</p>
                    <p v-for="a in assumed(t.id)" :key="a.text" class="small unsure">{{ a.text }}</p>
                </li>
                <li v-for="t in away" :key="t.id" role="group" :aria-label="`${t.name}, left out`">
                    <div class="lane">
                        <span class="color empty" />
                        <span class="gone">{{ t.name }}</span>
                        <span class="made small soft">{{ stavesInWords(proposal, t) }}, left out</span>
                        <span class="row acts">
                            <button type="button" class="button" :data-toggle="t.id" :aria-label="`Bring back ${t.name}`" @click="toggle(t.id, q.change((now) => broughtBack(proposal!, now, t)))">
                                Bring back
                            </button>
                        </span>
                    </div>
                </li>
            </ul>
            <div class="stack">
                <label class="row">
                    <strong>Tempo</strong>
                    <input
                        class="field tempo"
                        inputmode="decimal"
                        :value="value.tempo"
                        @change="set($event, (tempo, now) => ({ ...now, tempo: Number(tempo.replace(',', '.')) }), () => String(value!.tempo))"
                    />
                    <span>quarter notes a minute, at the start</span>
                </label>
                <p v-for="a in assumed(null)" :key="a.text" class="small unsure">{{ a.text }}</p>
            </div>
            <section v-if="unsure.length" class="stack" aria-labelledby="unsure">
                <h3 id="unsure">Lines that are not certain</h3>
                <p class="small">Some tracks are hidden here, so which staff belongs to which track is a guess. Look at these lines again in the tab.</p>
                <figure v-for="s in all ? unsure : unsure.slice(0, FEW)" :key="s.first">
                    <figcaption class="small">Page {{ s.page }}, {{ barsOf(s) }}</figcaption>
                    <SheetStrip :song="song.id" :page="s.page" :top="s.top" :bottom="s.bottom" :alt="`Page ${s.page}, ${barsOf(s)}`" lazy />
                </figure>
                <div v-if="unsure.length > FEW && !all"><button type="button" class="button" @click="all = true">Show all {{ unsure.length }} lines</button></div>
            </section>
        </template>
    </main>
    <AnswerBar
        :song="song"
        checkpoint="tracks"
        label="Write the tab"
        text="You can change this later, and the pages are not read again."
        :error="error"
        :busy="busy || !question"
        :confirmed="question?.confirmed ?? false"
        :changed="changed"
        :consequences="consequences"
        @confirm="q.confirm"
        @save="q.save"
        @close="consequences = null"
    />
    <LeaveDialog v-if="leaving" @leave="leave" @stay="leaving = null">Your changes to the tracks are lost. Choose "Write the tab" to keep them.</LeaveDialog>
</template>

<style scoped>
/* The names have a column of their own, so that they hide no note. Not so high that the list below is out of sight. */
.picture {
    container-type: inline-size;
    --names: clamp(84px, 13%, 170px);
    position: relative;
    max-width: min(1320px, max(46vh, 300px) * var(--shape) + var(--names));
    padding-left: var(--names);
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 6px;
    overflow: hidden;
}
.band {
    position: absolute;
    left: 0;
    right: 0;
    border-left: 6px solid var(--color);
    background: color-mix(in srgb, var(--color) 22%, transparent);
    pointer-events: none;
    overflow: hidden;
}
.band.chosen {
    background: color-mix(in srgb, var(--color) 42%, transparent);
    outline: 2px solid var(--color);
    outline-offset: -2px;
}
.band.away {
    border-left-style: dashed;
    background: repeating-linear-gradient(135deg, rgba(143, 157, 176, 0.35) 0 3px, transparent 3px 9px);
}
.band span {
    display: block;
    max-width: calc(var(--names) - 6px);
    width: 170px;
    padding: 2px 8px;
    font-size: 13px;
    line-height: 1.3;
    font-weight: 600;
    color: var(--bright);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}
.band small {
    display: block;
    font-weight: 400;
    color: var(--text);
}
/* Where a staff is lower than two lines of words. */
@container (max-width: 760px) {
    .band small {
        display: none;
    }
    .band span {
        padding: 0 6px;
        font-size: 11px;
    }
}
ul {
    border-bottom: 1px solid var(--line);
}
li {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 14px 0;
    border-top: 1px solid var(--line);
}
.lane {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    gap: 10px 14px;
}
.lane label {
    display: flex;
    flex-direction: column;
    gap: 4px;
    font-size: 13px;
    color: var(--soft);
}
.lane .field {
    font-size: 15px;
}
.color {
    align-self: stretch;
    width: 8px;
    min-height: 40px;
    border-radius: 2px;
}
.color.empty {
    border: 1px dashed var(--soft);
}
.name .field {
    width: 200px;
    font-weight: 600;
}
.tuning .field {
    width: 176px;
}
.capo .field {
    width: 68px;
}
.fixed,
.made,
.gone {
    min-height: 40px;
    display: inline-flex;
    align-items: center;
}
.fixed {
    font-size: 15px;
    color: var(--bright);
}
.gone {
    color: var(--soft);
}
.acts {
    margin-left: auto;
}
.tempo {
    width: 84px;
}
.unsure {
    color: var(--doubt);
}
figure {
    margin: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
    max-width: 900px;
}
</style>
