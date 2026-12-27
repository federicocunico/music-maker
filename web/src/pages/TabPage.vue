<script setup lang="ts">
/** The finished tab: hear it against the recording, or see it beside its sheet, settle doubts, edit, save and export. */
import * as alphaTab from "@coderline/alphatab";
import { computed, onMounted, onUnmounted, reactive, ref, shallowRef, watch } from "vue";
import { api, type Kinds, type ScoreInfo, type SheetScoreInfo, type Song, type StemId, type Version } from "../api.ts";
import { base64, clock, colorOf, count, once } from "../common.ts";
import LeaveDialog from "../components/LeaveDialog.vue";
import ModalDialog from "../components/ModalDialog.vue";
import PlayButton from "../components/PlayButton.vue";
import SongStrip from "../components/SongStrip.vue";
import { KeyboardController } from "../editor/keyboard-controller.ts";
import { useLeaving } from "../leaving.ts";
import { usePlayer } from "../playback/key.ts";
import { clickTrack } from "../playback/wav.ts";
import { commands } from "../review/commands.ts";
import type { Beat, Note } from "../review/notes.ts";
import { Session } from "../review/session.ts";
import { synthesize } from "../review/synth.ts";
import BarBand from "../tab/BarBand.vue";
import CheckPanel from "../tab/CheckPanel.vue";
import EditPanel from "../tab/EditPanel.vue";
import MixerPanel, { type Channel } from "../tab/MixerPanel.vue";
import ScoreView from "../tab/ScoreView.vue";
import ReferenceDialog from "../tab/ReferenceDialog.vue";
import RetryPanel from "../tab/RetryPanel.vue";
import SheetPanel from "../tab/SheetPanel.vue";
import SheetView from "../tab/SheetView.vue";
import TabDialogs, { type DialogName } from "../tab/TabDialogs.vue";

const props = defineProps<{ song: Song }>();
const player = usePlayer();
const view = ref<InstanceType<typeof ScoreView>>();
const session = shallowRef<Session | null>(null);
const info = shallowRef<ScoreInfo | SheetScoreInfo | null>(null);
/** The same when there is a sheet and no recording. */
const sheet = computed(() => (info.value?.source === "sheet" ? info.value : null));
const describe = (): Promise<ScoreInfo | SheetScoreInfo> => (props.song.source === "sheet" ? api.sheetScore(props.song.id) : api.score(props.song.id));
/** The generated tab that what is open was made from. It may be written again meanwhile, in another window. */
let madeFrom = "";
const kinds = shallowRef<Kinds>({ kinds: [], tunings: [] });
const versions = ref<Version[]>([]);
const open = ref("generated");
const error = ref("");
const panel = ref<"check" | "edit">("check");
const dialog = ref<DialogName | "referenceDialog" | null>(null);
const state = computed(() => session.value?.state ?? null);
const shown = computed(() => state.value?.tracks[state.value.track] ?? null);

// --- playing techniques, looked for after the tab is written ---

const techniquesDone = computed(() => props.song.stages.find((s) => s.name === "techniques")?.done ?? true);
const looking = computed(() => props.song.job?.active ?? false);

async function lookForTechniques() {
    try {
        await api.run(props.song.id);
    } catch (e) {
        state.value!.message = (e as Error).message;
    }
}

watch(techniquesDone, async (done) => {
    if (done && session.value) {
        const fresh = await describe();
        if (fresh.score !== madeFrom) {
            return; // about another tab than the one shown
        }
        info.value = fresh;
        if (open.value === "generated") {
            session.value.state.techniques = fresh.techniques;
        }
    }
});

// --- opening a version ---

async function load(version: string) {
    error.value = "";
    try {
        // The generated tab is described again: suggestions turned down meanwhile are left out, and
        // it may have been written again. A saved version opens also when that tab is gone.
        const [file, saved, fresh] = await Promise.all([
            api.tab(props.song.id, version),
            version === "generated" ? null : api.version(props.song.id, version),
            session.value ? describe().catch((e) => (version === "generated" ? Promise.reject(e) : null)) : null,
        ]);
        if (fresh) {
            info.value = fresh;
        }
        const scoreInfo = info.value!;
        const settings = view.value!.api!.settings;
        const score = alphaTab.importer.ScoreLoader.loadScoreFromBytes(file, settings);
        const review = saved?.review ?? scoreInfo;
        const keep = state.value?.track ?? 0;
        session.value = new Session(score, settings, review, { render: (next) => view.value?.draw(next, session.value?.controller.cursor.trackIndex ?? 0) });
        open.value = version;
        madeFrom = saved?.score ?? scoreInfo.score;
        range.first = range.last = 0;
        session.value.showTrack(Math.min(keep, score.tracks.length - 1));
        view.value!.draw(score, session.value.state.track);
        refreshSounds();
    } catch (e) {
        error.value = (e as Error).message;
    }
}

onMounted(async () => {
    try {
        const [score, list, all] = await Promise.all([describe(), api.versions(props.song.id), api.kinds()]);
        info.value = score;
        versions.value = list;
        kinds.value = all;
    } catch (e) {
        error.value = (e as Error).message;
        return;
    }
    // The last edited version, unless the tab was written again after it. The newest comes first.
    const edited = versions.value.filter((v) => v.id !== "generated" && !v.outdated);
    await load(edited[0]?.id ?? "generated");
});

const outdated = computed(() => versions.value.filter((v) => v.outdated));
const isOutdated = computed(() => versions.value.find((v) => v.id === open.value)?.outdated ?? false);
function versionName(v: Version): string {
    if (v.id === "generated") {
        return props.song.source === "sheet" ? "As read" : "As transcribed";
    }
    const when = v.created ? new Date(v.created).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";
    return `Version ${v.id}, ${when}${v.outdated ? " (earlier tab)" : ""}`;
}

// --- unsaved changes ---

const { leaving, ask, leave } = useLeaving(() => state.value?.dirty ?? false);
function chooseVersion(e: Event) {
    const select = e.target as HTMLSelectElement;
    const next = select.value;
    select.value = open.value;
    ask(() => void load(next));
}

// --- saving and exporting ---

const busy = ref<"save" | "export" | null>(null);
const exported = ref<{ folder: string | null; files: string[] } | null>(null);


async function store(): Promise<void> {
    const it = session.value!;
    const { gp, sync, review } = it.export();
    const revision = it.state.revision;
    const { id } = await api.save(props.song.id, { gp: base64(gp), score: madeFrom, sync, review });
    if (it.state.revision === revision) {
        it.controller.markSaved();
        it.state.dirty = false;
    }
    open.value = id;
    // It is saved also when the tab it was made from is gone, and with it the list.
    versions.value = await api.versions(props.song.id).catch(() => versions.value);
}

async function act(what: "save" | "export") {
    if (busy.value || !session.value) {
        return;
    }
    busy.value = what;
    error.value = "";
    try {
        if (session.value.state.dirty || (what === "save" && open.value === "generated")) {
            await store();
        }
        if (what === "export") {
            exported.value = await api.export(props.song.id, open.value);
        }
    } catch (e) {
        error.value = (e as Error).message;
    }
    busy.value = null;
}

// --- sound ---

const channel = (id: string, name: string, color: string, volume: number, mute: boolean): Channel => ({ id, name, color, volume, solo: false, mute });
// Lead and rhythm together are the guitar track, so with them it would sound twice.
const recording = reactive(once((props.song.stems ?? []).filter((s) => s.active)).map((s) => channel(s.id, s.name, colorOf(s.kind), 80, false)));
const tabChannels = reactive(new Map<string, Channel>());
const tab = computed(() =>
    (state.value?.tracks ?? []).map((t) => {
        const id = `tab:${t.id}`;
        if (!tabChannels.has(id)) {
            // Against a recording the tab is asked for; without one it is all there is to hear.
            tabChannels.set(id, props.song.source === "sheet" ? channel(id, t.name, colorOf(t.kind), 80, false) : channel(id, t.name, colorOf(t.kind), 60, true));
        }
        const c = tabChannels.get(id)!;
        c.name = t.name;
        return c;
    }),
);
const metronome = ref(false);

/** Where the shown part is heard; one added in the editor, where its kind mostly is. */
const heardOn = computed<StemId | null>(() => {
    const here = shown.value;
    return info.value?.tracks.find((t) => t.id === here?.id)?.stem ?? kinds.value.kinds.find((k) => k.id === here?.kind)?.stem ?? null;
});
/** Solo the shown part, in the recording and in the tab, and follow it from part to part. */
const only = ref(false);
function compare() {
    for (const c of recording) {
        // The whole of a split instrument is its parts together.
        const whole = props.song.stems?.find((s) => s.id === c.id)?.part_of;
        c.solo = only.value && (c.id === heardOn.value || whole === heardOn.value);
    }
    for (const c of tab.value) {
        c.solo = only.value && c.id === `tab:${shown.value?.id}`;
        if (c.solo) {
            c.mute = false;
        }
    }
}
watch(dialog, () => (state.value!.message = ""));
watch([only, () => shown.value?.id], ([on], [was]) => (on || was) && compare());

watch(
    [recording, tab, metronome, () => [...tabChannels.values()].map((c) => [c.volume, c.solo, c.mute])],
    () => {
        const all = [...recording, ...tab.value];
        const solo = all.some((c) => c.solo);
        const volumes = Object.fromEntries(all.map((c) => [c.id, c.mute || (solo && !c.solo) ? 0 : c.volume / 100]));
        player.mix({ ...volumes, click: metronome.value ? 0.6 : 0 });
    },
    { immediate: true },
);

/** Parts that changed are played again by the synthesizer, the next time they are heard. */
function refreshSounds() {
    const it = session.value;
    if (!it) {
        return;
    }
    if (it.sheet) {
        const end = it.times().at(-1)!;
        if (end !== player.duration) {
            player.setDuration(end);
            if (looping.value) {
                loop(true); // the same bars, which may be at another time now
            }
        }
    }
    for (const id of it.silent) {
        player.make(`tab:${id}`, () => {
            const index = it.state.tracks.findIndex((t) => t.id === id);
            return synthesize(view.value!.api!, it.score, index, it.times(), player.duration);
        });
    }
    it.silent.clear();
    const bars = [...it.score.masterBars.map((b) => b.timeSignatureNumerator), ...it.times()].join();
    if (bars !== clicked) {
        clicked = bars;
        player.make("click", async () => {
            const times = it.times();
            const firsts = new Set<number>();
            const beats = it.score.masterBars.flatMap((b, i) => {
                const n = b.timeSignatureNumerator;
                return Array.from({ length: n }, (_, k) => times[i] + ((times[i + 1] - times[i]) * k) / n);
            });
            let at = 0;
            for (const b of it.score.masterBars) {
                firsts.add(at);
                at += b.timeSignatureNumerator;
            }
            return clickTrack(beats, (n) => firsts.has(n), player.duration);
        });
    }
}
let clicked = "";
let waiting = 0;
watch(
    () => state.value?.revision,
    () => {
        clearTimeout(waiting);
        waiting = window.setTimeout(refreshSounds, 250);
    },
);

// --- where we are ---

const range = reactive({ first: 0, last: 0 });
const looping = computed(() => player.state.loop !== null);
const bars = computed(() => (state.value && state.value.revision >= 0 ? session.value!.score.masterBars.length : 0));
const times = computed(() => (state.value && state.value.revision >= 0 ? session.value!.times() : null));
const place = computed(() => {
    if (!session.value || !bars.value) {
        return "";
    }
    const { bar, tick } = session.value.placeAt(player.state.position);
    return `bar ${bar + 1}, beat ${Math.floor(tick / (3840 / session.value.score.masterBars[bar].timeSignatureDenominator)) + 1}`;
});
const rangeName = computed(() => (range.first === range.last ? `bar ${range.first + 1}` : `bars ${range.first + 1} to ${range.last + 1}`));
const doubts = computed(() => {
    const counts = new Array<number>(bars.value).fill(0);
    if (state.value && state.value.revision >= 0) {
        [...session.value!.marksHere(), ...session.value!.doubtsHere()].forEach((m) => counts[m.bar]++);
    }
    return counts;
});

/** Seconds in the song, which editing changes when there is no recording. */
const length = computed(() => (props.song.source === "sheet" ? (times.value?.at(-1) ?? props.song.duration ?? 1) : props.song.duration));

/** The bar that the sheet shows: that of the cursor or that of the sound, whichever moved last. */
const followed = ref(0);
watch(
    () => [state.value?.bar ?? 0, state.value?.beat, state.value?.track] as const,
    ([bar], [before]) => {
        if (!player.state.playing || bar !== before) {
            followed.value = bar;
        }
    },
);
watch(
    () => (sheet.value && session.value && player.state.playing ? session.value.placeAt(player.state.position).bar : null),
    (bar) => (followed.value = bar ?? followed.value),
);
const printed = computed(() => (state.value && state.value.revision >= 0 ? session.value!.printedBar(followed.value) : null));

function setRange(first: number, last: number) {
    const top = bars.value - 1;
    range.first = Math.max(0, Math.min(first, last, top));
    range.last = Math.max(0, Math.min(Math.max(first, last), top));
    if (looping.value) {
        loop(true);
    }
}
/** Fewer bars than before: what is repeated stays inside the song. */
watch(bars, (now) => range.last >= now && now > 0 && setRange(range.first, range.last));
function loop(on: boolean) {
    const t = times.value!;
    player.setLoop(on ? { start: Math.max(0, t[range.first]), end: t[range.last + 1] } : null);
}
function typed(e: Event, which: "first" | "last") {
    const value = Number((e.target as HTMLInputElement).value) - 1;
    setRange(which === "first" ? value : Math.min(range.first, value), which === "last" ? value : Math.max(range.last, value));
}

/** The cursor moved: the sound goes there too, unless it is playing a chosen place. */
watch(
    () => [state.value?.bar, state.value?.beat, state.value?.track],
    () => {
        const it = session.value;
        const r = it?.controller.cursor.resolve();
        if (!it || !r) {
            return;
        }
        if (!looping.value && (range.first === range.last || it.state.bar < range.first || it.state.bar > range.last)) {
            setRange(it.state.bar, it.state.bar);
        }
        if (!player.state.playing) {
            player.seek(Math.max(0, it.secondsAt(it.state.bar, r.beat.playbackStart)));
        }
    },
);

function pick(beat: Beat, note: Note | null, string: number | undefined, extend: boolean) {
    const it = session.value!;
    const { index } = beat.voice.bar;
    if (extend) {
        setRange(Math.min(it.state.bar, index), Math.max(it.state.bar, index));
        return;
    }
    it.pick(beat, note, string);
    if (!looping.value) {
        setRange(index, index);
    } else if (index < range.first || index > range.last) {
        setRange(index, index + range.last - range.first);
    }
    player.seek(Math.max(0, it.secondsAt(index, beat.playbackStart)));
}
/** A click on the strip also moves the cursor, so that the score shows that place. */
function seek(seconds: number) {
    const it = session.value;
    player.seek(seconds);
    if (it) {
        const { bar, tick } = it.placeAt(seconds);
        const { beats } = it.score.tracks[it.state.track].staves[0].bars[bar].voices[0];
        it.goTo(beats.findLast((b) => b.playbackStart <= tick + 1) ?? beats[0]);
    }
}
function hear() {
    const { bar } = state.value!;
    setRange(bar, bar);
    loop(true);
    void player.play();
}

// --- commands ---

const needsNote = (name: DialogName) => () =>
    session.value!.here(() => {
        if (session.value!.controller.cursor.resolve()?.note) {
            dialog.value = name;
        } else {
            state.value!.message = "Put the cursor on a note first.";
        }
    });
const outside = {
    playPause: () => player.toggle(),
    playFromBarStart: () => {
        player.seek(Math.max(0, times.value![state.value!.bar]));
        void player.play();
    },
    escape: () => player.pause(),
    save: () => void act("save"),
    export: () => void act("export"),
    bendDialog: needsNote("bendDialog"),
    trillDialog: needsNote("trillDialog"),
    barDialog: () => (dialog.value = "barDialog"),
    tracksDialog: () => (dialog.value = "tracksDialog"),
    help: () => (dialog.value = "help"),
    referenceDialog: () => (dialog.value = "referenceDialog"),
};
const run = computed(() => (session.value ? commands(session.value, outside as Record<string, () => void>) : () => {}));
const keyboard = new KeyboardController((command, arg) => run.value(command, arg));
/** The last Space played or paused, so its release must not press the focused button. */
let spaceUsed = false;
function key(e: KeyboardEvent) {
    const at = e.target as HTMLElement;
    // Enter belongs to the button that has the focus. Space always plays.
    const taken = !!at.closest?.("button, a") && ["Enter", "NumpadEnter"].includes(e.code);
    // The arrows scroll the picture of the sheet while it has the focus: only what is no key of the score is taken there.
    const outside = ["Space", "Escape", "Slash"].includes(e.code) || (e.ctrlKey && ["KeyZ", "KeyY", "KeyS"].includes(e.code));
    const reading = !!at.closest?.("[data-reading]") && !outside;
    const free = !!session.value && !taken && !reading && !dialog.value && !leaving.value && !exported.value;
    const handled = free && keyboard.handleKeydown(e);
    if (e.code === "Space") {
        spaceUsed = handled;
    }
}
/** Some browsers press a button on the release of Space even when the press was cancelled. */
function released(e: KeyboardEvent) {
    if (e.code === "Space" && spaceUsed) {
        e.preventDefault();
        spaceUsed = false;
    }
}
window.addEventListener("keydown", key);
window.addEventListener("keyup", released);

onUnmounted(() => {
    clearTimeout(waiting);
    window.removeEventListener("keydown", key);
    window.removeEventListener("keyup", released);
    player.mix({});
});
</script>

<template>
    <div class="tab">
        <Teleport to="#actions">
            <span v-if="state?.dirty" class="small soft">Not saved</span>
            <select class="field small" :value="open" aria-label="Version" @change="chooseVersion">
                <option v-for="v in versions" :key="v.id" :value="v.id">{{ versionName(v) }}</option>
            </select>
            <button type="button" class="button" :disabled="!state?.dirty || !!busy" @click="act('save')">{{ busy === "save" ? "Saving…" : "Save a version" }}</button>
            <button type="button" class="button primary" :disabled="!state || !!busy" @click="act('export')">{{ busy === "export" ? "Exporting…" : "Export" }}</button>
        </Teleport>

        <p v-if="error" role="alert" class="alert notice">{{ error }}</p>
        <p v-if="isOutdated" class="notice small">This version was edited before the tab was written again. Newer answers are not in it.</p>
        <p v-else-if="outdated.length && open === 'generated'" class="notice small">
            The tab was written again. Your earlier edits are safe in the list of versions: {{ count(outdated.length, "version") }}.
        </p>

        <section class="transport" aria-label="Playback">
            <div class="row">
                <PlayButton name="from here" :on="player.state.playing" :busy="player.state.loading.length > 0 && !player.state.playing" @click="player.toggle()" />
                <span class="mono time">{{ clock(player.state.position) }}</span>
                <span class="small place">{{ place }}</span>
                <div class="row" role="group" aria-label="Speed">
                    <button v-for="s in [0.5, 0.75, 1]" :key="s" type="button" class="button" :aria-pressed="player.state.speed === s" @click="player.setSpeed(s)">
                        {{ 100 * s }}%
                    </button>
                </div>
                <div class="row bars small">
                    <label>Bars <input class="field" type="number" min="1" :max="bars" :value="range.first + 1" @change="typed($event, 'first')" /></label>
                    <label>to <input class="field" type="number" min="1" :max="bars" :value="range.last + 1" @change="typed($event, 'last')" /></label>
                    <button type="button" class="button" :aria-pressed="looping" :aria-label="`Repeat ${rangeName}`" @click="loop(!looping)">Repeat</button>
                </div>
                <button type="button" class="button" :aria-pressed="metronome" @click="metronome = !metronome">Metronome</button>
                <span class="legend small"><span class="hatch" />{{ sheet ? "places to check" : "doubtful notes" }} in each bar</span>
            </div>
            <SongStrip
                :song="song.id"
                :duration="length"
                :position="player.state.position"
                :bar-times="times"
                :doubts="doubts"
                :ranges="looping && times ? [{ start: times[range.first], end: times[range.last + 1], name: rangeName }] : []"
                seekable
                @seek="seek"
            >
                <BarBand v-if="song.source === 'sheet'" :session="session" :times="times" />
            </SongStrip>
            <p v-if="player.state.error" role="alert" class="small">{{ player.state.error }}</p>
        </section>

        <div class="columns">
            <MixerPanel :recording="recording" :tab="tab" :loading="player.state.loading" :part="shown?.name.toLowerCase() ?? ''" :only="only" @only="only = $event" />
            <section class="score">
                <div class="parts" role="tablist" aria-label="Parts">
                    <button
                        v-for="(t, i) in state?.tracks ?? []"
                        :key="t.id"
                        type="button"
                        role="tab"
                        :title="t.name"
                        :aria-selected="i === state!.track"
                        @click="session!.showTrack(i)"
                    >
                        {{ t.name }}
                    </button>
                </div>
                <SheetView
                    v-if="sheet && shown"
                    :song="song.id"
                    :pages="sheet.pages"
                    :places="sheet.places"
                    :bar="printed"
                    :number="followed + 1"
                    :track="shown.id"
                    :name="shown.name"
                />
                <ScoreView
                    ref="view"
                    :session="session"
                    :position="player.state.position"
                    :playing="player.state.playing"
                    :range="looping || range.first !== range.last ? range : null"
                    :label="`Tab of ${shown?.name ?? 'the song'}. Arrow keys move, numbers write frets, question mark lists all keys.`"
                    @pick="pick"
                />
            </section>
            <aside v-if="session && state" aria-label="Check and edit" class="side">
                <div class="row">
                    <button type="button" class="button" :aria-pressed="panel === 'check'" @click="panel = 'check'">Check</button>
                    <button type="button" class="button" :aria-pressed="panel === 'edit'" @click="panel = 'edit'">Edit</button>
                    <span class="undo row">
                        <button type="button" class="button" :disabled="!state.canUndo" title="Undo (Ctrl+Z)" @click="session.undo()">Undo</button>
                        <button type="button" class="button" :disabled="!state.canRedo" title="Redo (Ctrl+Y)" @click="session.redo()">Redo</button>
                    </span>
                </div>
                <p v-if="state.message" role="status" class="small message">{{ state.message }}</p>
                <SheetPanel v-if="panel === 'check' && sheet" :session="session" :assumed="sheet.assumed" :repeats="sheet.repeats" @hear="hear" />
                <CheckPanel
                    v-else-if="panel === 'check'"
                    :session="session"
                    :passes="info!.passes"
                    :techniques-missing="!techniquesDone"
                    :looking="looking"
                    @hear="hear"
                    @look="lookForTechniques"
                />
                <template v-else>
                    <EditPanel :session="session" :range="range" @command="(name, arg) => run(name, arg)" />
                    <RetryPanel v-if="!sheet" :song="song" :session="session" :range="range" :kinds="kinds" :heard="heardOn" />
                </template>
            </aside>
        </div>

        <ReferenceDialog
            v-if="dialog === 'referenceDialog' && session"
            :song="song.id"
            :session="session"
            :first="range.first"
            :last="range.last"
            @close="dialog = null"
        />
        <TabDialogs v-else-if="dialog && dialog !== 'referenceDialog' && session" :name="dialog" :session="session" :kinds="kinds" @close="dialog = null" />
        <LeaveDialog v-if="leaving" @leave="leave" @stay="leaving = null">The changes after the last saved version are lost.</LeaveDialog>
        <ModalDialog v-if="exported" title="The tab is exported" @close="exported = null">
            <p v-if="exported.folder">The files are in <span class="mono folder">{{ exported.folder }}</span></p>
            <p v-else>Choose what to download:</p>
            <ul class="stack">
                <li v-for="f in exported.files" :key="f"><a :href="api.exportUrl(song.id, f)" :download="f">{{ f }}</a></li>
            </ul>
            <p v-if="sheet" class="small soft">It opens in Guitar Pro and in every program that reads .gp files.{{ sheet.repeats ? " Repeats are written in it as on the sheet." : "" }}</p>
            <p v-else class="small soft">The file with audio plays the recording in Guitar Pro 8. The other one is small and opens in every program that reads .gp files.</p>
            <template #actions><button type="button" class="button primary" @click="exported = null">Done</button></template>
        </ModalDialog>
    </div>
</template>

<style scoped>
.tab {
    flex: 1 1 auto;
    min-height: 0;
    display: flex;
    flex-direction: column;
}
.notice {
    max-width: none;
    margin: 0;
    padding: 10px 28px;
    border-bottom: 1px solid var(--line);
    color: var(--doubt);
}
.notice.alert {
    border: 0;
    border-bottom: 1px solid var(--danger);
    border-radius: 0;
    color: var(--danger);
}
.transport {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding: 14px 28px 8px;
    border-bottom: 1px solid var(--line);
}
.transport > .row {
    gap: 10px 18px;
}
.time {
    font-size: 16px;
    color: var(--bright);
    min-width: 4ch;
}
.place {
    min-width: 11ch;
    color: var(--soft);
}
.bars .field {
    width: 68px;
    margin-left: 4px;
}
.legend {
    margin-left: auto;
    display: inline-flex;
    align-items: center;
    gap: 8px;
}
.hatch {
    width: 22px;
    height: 12px;
    background: var(--hatch);
}
.columns {
    flex: 1 1 auto;
    min-height: 0;
    display: grid;
    grid-template-columns: 250px minmax(0, 1fr) 360px;
    grid-template-rows: minmax(0, 1fr);
}
.score {
    container-type: size;
    display: flex;
    flex-direction: column;
    min-height: 0;
    background: var(--paper);
    color: var(--ink);
}
.parts {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    padding: 10px 20px;
    border-bottom: 1px solid #d7dbe2;
}
.parts button {
    max-width: min(100%, 320px);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    min-height: 36px;
    padding: 0 14px;
    border: 0;
    border-radius: 6px;
    background: transparent;
    color: var(--ink);
    font-size: 14px;
    cursor: pointer;
}
.parts button:hover {
    background: #e3e6ec;
}
.parts button[aria-selected="true"] {
    background: var(--ink);
    color: #fff;
}
.parts button:focus-visible {
    outline-color: var(--primary);
}
.side {
    display: flex;
    flex-direction: column;
    gap: 16px;
    padding: 20px 28px 24px 20px;
    overflow-y: auto;
}
.undo {
    margin-left: auto;
}
.message {
    padding: 10px 12px;
    border: 1px solid var(--doubt);
    border-radius: 6px;
}
.folder {
    overflow-wrap: anywhere;
}
@media (min-width: 1101px) {
    /* Each column scrolls by itself, so that playback stays on the screen. */
    :global(.page:has(.tab)) {
        height: 100vh;
        min-height: 620px;
    }
}
@media (max-width: 1100px) {
    .columns {
        display: flex;
        flex-direction: column;
    }
    .score {
        height: 70vh;
        order: -1;
    }
}
</style>
