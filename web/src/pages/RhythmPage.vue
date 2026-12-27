<script setup lang="ts">
import { computed, ref, watch, watchEffect } from "vue";
import type { RhythmValue, SoundSong } from "../api.ts";
import { clock } from "../common.ts";
import AnswerBar from "../components/AnswerBar.vue";
import PlayButton from "../components/PlayButton.vue";
import SongStrip from "../components/SongStrip.vue";
import WaveForm from "../components/WaveForm.vue";
import { usePlayer } from "../playback/key.ts";
import { clickTrack } from "../playback/wav.ts";
import { useSolo } from "../playback/solo.ts";
import { snapTempo, TapTempo } from "./tempo.ts";
import { useQuestion } from "./useQuestion.ts";

/** Seconds shown in the close-up of the drums. */
const SPAN = 8;

const props = defineProps<{ song: SoundSong }>();
const emit = defineEmits<{ answered: [] }>();
const player = usePlayer();
const solo = useSolo(player);
const q = useQuestion<RhythmValue>(props.song, "rhythm", () => emit("answered"));
const { question, value, view, error, busy, changed, consequences } = q;

const click = ref(true);
const drumsOnly = ref(false);
const drums = computed(() => (props.song.stems?.some((s) => s.id === "drums" && s.active) ? "drums" : null));
const sources = computed(() => [drumsOnly.value && drums.value ? drums.value : "mix", ...(click.value ? ["click"] : [])]);
const toggle = (from?: number) => solo.toggle("rhythm", sources.value, from);
watch(sources, () => player.mix(Object.fromEntries(sources.value.map((s) => [s, 1]))));

const beats = computed(() => view.value?.beats ?? []);
const perBar = computed(() => value.value?.beats_per_bar ?? 4);
const barTimes = computed(() => beats.value.filter((_, i) => i % perBar.value === 0));
const firstBeat = computed(() => {
    const time = barTimes.value[0] ?? 0;
    return time < 0
        ? `Bar 1 starts ${(-time).toFixed(2)} seconds before the recording, which begins inside it.`
        : `Now at ${time.toFixed(2)} seconds.`;
});
watch(beats, (list) => {
    if (list.length) {
        void player.samples16("click", clickTrack(list, (n) => n % perBar.value === 0, player.duration));
    }
});

// --- close-up ---

const from = ref(0);
watchEffect(() => {
    const at = player.state.position;
    if (at < from.value || at >= from.value + SPAN) {
        from.value = Math.max(0, Math.floor(at / SPAN) * SPAN);
    }
});
const dragged = ref<number | null>(null);
const lines = computed(() =>
    beats.value
        .map((time, i) => ({ time: time + (dragged.value ?? 0), strong: i % perBar.value === 0, bar: Math.floor(i / perBar.value) + 1 }))
        .filter((l) => l.time >= from.value && l.time < from.value + SPAN),
);
const left = (time: number) => `${(100 * (time - from.value)) / SPAN}%`;

const closeUp = ref<HTMLElement>();
function drag(e: PointerEvent) {
    const width = closeUp.value!.clientWidth;
    const start = e.clientX;
    const handle = e.currentTarget as HTMLElement;
    handle.setPointerCapture(e.pointerId);
    handle.onpointermove = (m) => (dragged.value = ((m.clientX - start) / width) * SPAN);
    handle.onpointerup = async () => {
        handle.onpointermove = handle.onpointerup = null;
        if (dragged.value) {
            await move(dragged.value);
        }
        dragged.value = null;
    };
}
const move = (seconds: number) => q.run(`first ${(value.value!.first_downbeat + seconds).toFixed(4)}`);

// --- settings ---

const suggested = computed(() => question.value?.proposal.value ?? null);
const same = (a: number, b: number) => Math.abs(a - b) < 0.01 * b;

/** The suggested beats counted at another speed, keeping the other settings. */
async function setSpeed(command: string | null) {
    const suggestion = suggested.value!;
    await q.change(({ beats_per_bar, first_downbeat }) => ({ ...suggestion, beats_per_bar, first_downbeat }), ...(command ? [command] : []));
}

const taps = new TapTempo();
const tapped = ref("");
async function tap() {
    const heard = taps.tap(performance.now() / 1000);
    if (!heard) {
        tapped.value = "Keep tapping";
        return;
    }
    const { bpm, factor } = snapTempo(heard, suggested.value!.bpm);
    tapped.value = `You tapped ${Math.round(heard)}`;
    if (factor === 1 || factor === 2 || factor === 0.5) {
        await setSpeed(factor === 1 ? null : factor === 2 ? "double" : "half");
    } else {
        await q.run(`bpm ${bpm.toFixed(2)}`);
    }
}
/** What is being typed, which must not go back to the old speed while the song plays. */
const typing = ref<string | null>(null);
function typed(text: string) {
    typing.value = null;
    void q.run(`bpm ${text}`);
}

const spots = computed(() => (question.value?.proposal.uncertain ?? []).filter((u) => u.from !== undefined));
const REASONS: Record<string, string> = {
    tempo: "No steady beat was found. The speed below is only a starting point: tap it.",
    "first downbeat": "It is unclear which beat starts the bar. Check that the high click is the first one.",
};
const notes = computed(() => (question.value?.proposal.uncertain ?? []).flatMap((u) => REASONS[u.about] ?? []));
</script>

<template>
    <main>
        <div class="row top">
            <div class="stack">
                <h2>Does the click fall on the beat?</h2>
                <p>The high click is the first beat of a bar. If it lands elsewhere, drag a bar line or use the buttons below.</p>
                <p v-for="n in notes" :key="n" class="doubt">{{ n }}</p>
            </div>
            <div class="row">
                <PlayButton
                    name="the song with the click"
                    :on="solo.playing('rhythm')"
                    :busy="player.state.loading.length > 0"
                    @click="toggle()"
                />
                <button type="button" class="button" :aria-pressed="click" @click="click = !click">Click</button>
                <button v-if="drums" type="button" class="button" :aria-pressed="drumsOnly" @click="drumsOnly = !drumsOnly">Drums only</button>
                <button
                    type="button"
                    class="button"
                    :aria-pressed="player.state.speed === 0.5"
                    @click="player.setSpeed(player.state.speed === 1 ? 0.5 : 1)"
                >
                    Half speed
                </button>
            </div>
        </div>
        <section ref="closeUp" class="close" :aria-label="`Bar lines from ${clock(from)} to ${clock(from + SPAN)}`">
            <div class="drums">
                <WaveForm
                    :song="song.id"
                    :stem="drums ?? 'mix'"
                    color="#c3ccd6"
                    :height="146"
                    :start="from"
                    :end="from + SPAN"
                    :points="1200"
                />
            </div>
            <div v-for="l in lines" :key="l.time" class="line" :class="{ strong: l.strong }" :style="{ left: left(l.time) }">
                <span v-if="l.strong" class="handle" title="Drag to move every bar" @pointerdown.prevent="drag">{{ l.bar }}</span>
            </div>
            <div class="head" :style="{ left: left(player.state.position) }" />
        </section>
        <SongStrip
            :song="song.id"
            :duration="song.duration"
            :bar-times="barTimes"
            :position="player.state.position"
            :ranges="spots.map((s) => ({ start: s.from!, end: s.to!, name: 'Check here' }))"
            seekable
            @seek="player.seek"
        />
        <div v-if="value && suggested" class="settings">
            <section class="stack">
                <h3>Speed</h3>
                <p class="small">Tap your foot: if you count twice as fast or as slow, change it here.</p>
                <div class="row">
                    <button type="button" class="button" :aria-pressed="same(value.bpm, suggested.bpm / 2)" @click="setSpeed('half')">
                        {{ Math.round(suggested.bpm / 2) }}
                    </button>
                    <button type="button" class="button" :aria-pressed="same(value.bpm, suggested.bpm)" @click="setSpeed(null)">
                        {{ Math.round(suggested.bpm) }}
                    </button>
                    <button type="button" class="button" :aria-pressed="same(value.bpm, suggested.bpm * 2)" @click="setSpeed('double')">
                        {{ Math.round(suggested.bpm * 2) }}
                    </button>
                    <button type="button" class="button" @click="tap">Tap it</button>
                    <input
                        class="field bpm"
                        inputmode="decimal"
                        aria-label="Beats per minute"
                        :value="typing ?? value.bpm"
                        @blur="typing = null"
                        @input="typing = ($event.target as HTMLInputElement).value"
                        @change="typed(($event.target as HTMLInputElement).value)"
                    />
                </div>
                <p v-if="tapped" class="small soft" role="status">{{ tapped }}</p>
                <p v-if="value.tempo === 'variable'" class="small soft">
                    The speed changes during the song, so every beat has its own place. Typing a number makes it constant.
                </p>
            </section>
            <section class="stack">
                <h3>First beat of bar 1</h3>
                <p class="small">{{ firstBeat }} Move it if the bars start on the wrong beat.</p>
                <div class="row">
                    <button type="button" class="button" @click="q.run('shift -1')">One beat earlier</button>
                    <button type="button" class="button" @click="q.run('shift 1')">One beat later</button>
                </div>
            </section>
            <section class="stack">
                <h3>Beats in a bar</h3>
                <p class="small">Most songs have 4. Waltzes have 3.</p>
                <div class="row">
                    <button
                        v-for="n in [2, 3, 4, 5, 6, 7]"
                        :key="n"
                        type="button"
                        class="button"
                        :aria-pressed="value.beats_per_bar === n"
                        @click="q.run(`meter ${n}`)"
                    >
                        {{ n }}
                    </button>
                </div>
            </section>
            <section v-if="spots.length" class="stack spots">
                <h3>Listen here first</h3>
                <ul class="stack">
                    <li v-for="s in spots" :key="s.from" class="row">
                        <PlayButton
                            :name="`from ${clock(s.from!)}`"
                            color="var(--doubt)"
                            :on="false"
                            @click="player.seek(s.from!), player.state.playing || toggle(s.from)"
                        />
                        <span class="mono">{{ clock(s.from!) }} to {{ clock(s.to!) }}</span>
                    </li>
                </ul>
            </section>
        </div>
    </main>
    <AnswerBar
        :song="song"
        checkpoint="rhythm"
        label="Confirm the rhythm"
        text="These bars decide where every note is written, so this is the answer that matters most."
        :error="error || player.state.error || ''"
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
.top {
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
}
.doubt {
    color: var(--doubt);
}
.close {
    position: relative;
    height: 190px;
    background: var(--card);
    border-radius: 4px;
    overflow: hidden;
    user-select: none;
}
.drums {
    position: absolute;
    inset: 34px 0 auto;
    opacity: 0.75;
}
.line {
    position: absolute;
    top: 46px;
    bottom: 0;
    width: 1px;
    background: #6b7888;
}
.line.strong {
    top: 0;
    width: 2px;
    background: var(--bright);
}
.handle {
    position: absolute;
    top: 0;
    left: 0;
    min-width: 30px;
    padding: 3px 8px;
    background: var(--bright);
    color: var(--bg);
    font: 500 13px/1.4 var(--mono);
    cursor: ew-resize;
    touch-action: none;
}
.head {
    position: absolute;
    top: 0;
    bottom: 0;
    width: 2px;
    background: #f08a5d;
    pointer-events: none;
}
.settings {
    display: flex;
    flex-wrap: wrap;
    gap: 32px 40px;
}
.settings > section {
    flex: 1 1 300px;
}
.bpm {
    width: 84px;
}
</style>
