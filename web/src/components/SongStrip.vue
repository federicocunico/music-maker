<script setup lang="ts">
/** The song as one band, the same on every screen: sound, bars, and what needs attention. */
import { computed } from "vue";
import { clock } from "../common.ts";
import WaveForm from "./WaveForm.vue";

export interface Range {
    start: number;
    end: number;
    name: string;
    active?: boolean;
}

const props = defineProps<{
    song: string;
    duration: number;
    position?: number;
    /** Start of every bar and the end of the last. */
    barTimes?: number[] | null;
    ranges?: Range[];
    /** Things to check in each bar. */
    doubts?: number[];
    /** How much of the song is done, 0 to 1. */
    done?: number;
    seekable?: boolean;
}>();
const emit = defineEmits<{ seek: [seconds: number]; pick: [index: number] }>();

const pct = (seconds: number) => `${(100 * Math.min(Math.max(seconds, 0), props.duration)) / props.duration}%`;
const bars = computed(() => {
    const times = props.barTimes?.slice(0, -1) ?? [];
    const step = [1, 2, 4, 8, 16, 32, 64].find((s) => times.length / s <= 14) ?? 128;
    return times.map((time, i) => ({ time, number: i + 1 })).filter((b) => (b.number - 1) % step === 0);
});
const most = computed(() => Math.max(1, ...(props.doubts ?? [])));
const cells = computed(() =>
    (props.doubts ?? [])
        .map((n, i) => ({ n, start: props.barTimes?.[i] ?? 0, end: props.barTimes?.[i + 1] ?? 0 }))
        .filter((c) => c.n && c.start < props.duration),
);
</script>

<template>
    <div class="strip" role="group" aria-label="The whole song">
        <div v-if="doubts" class="doubts" role="img" aria-label="How much there is to check in each bar">
            <span
                v-for="c in cells"
                :key="c.start"
                :style="{ left: pct(c.start), width: `calc(${pct(c.end)} - ${pct(c.start)} - 1px)`, height: `${Math.max(2, (22 * c.n) / most)}px` }"
            />
        </div>
        <div class="sound">
            <!-- A song without a recording shows something else here, as high as this. -->
            <slot><WaveForm :song="song" stem="mix" :height="52" :points="1000" /></slot>
            <div v-if="done !== undefined" class="veil" :style="{ left: `${100 * done}%` }" />
            <div v-if="position !== undefined" class="head" :style="{ left: pct(position) }" />
            <input
                v-if="seekable"
                type="range"
                class="seek"
                min="0"
                :max="duration"
                step="0.1"
                :value="position ?? 0"
                aria-label="Position in the song"
                :aria-valuetext="clock(position ?? 0)"
                @input="emit('seek', Number(($event.target as HTMLInputElement).value))"
            />
            <component
                :is="r.active === undefined ? 'div' : 'button'"
                v-for="(r, i) in ranges ?? []"
                :key="`${r.start}-${r.name}`"
                :type="r.active === undefined ? undefined : 'button'"
                class="range"
                :class="{ active: r.active }"
                :title="r.name"
                :aria-label="r.active === undefined ? undefined : r.name"
                :style="{ left: pct(r.start), width: `calc(${pct(r.end)} - ${pct(r.start)})` }"
                @click="emit('pick', i)"
            />
        </div>
        <div class="numbers" aria-hidden="true">
            <span v-for="b in bars" :key="b.number" :style="{ left: pct(b.time) }">{{ b.number }}</span>
        </div>
    </div>
</template>

<style scoped>
.strip {
    display: flex;
    flex-direction: column;
    gap: 4px;
}
.doubts {
    position: relative;
    height: 22px;
}
.doubts span {
    position: absolute;
    bottom: 0;
    background: var(--hatch);
}
.sound {
    position: relative;
    background: var(--card);
    border-radius: 4px;
}
.veil {
    position: absolute;
    inset: 0;
    background: rgba(13, 16, 21, 0.72);
}
.head {
    position: absolute;
    top: -4px;
    bottom: -4px;
    width: 2px;
    margin-left: -1px;
    background: var(--bright);
    pointer-events: none;
    z-index: 2;
}
.seek {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    margin: 0;
    opacity: 0;
    cursor: pointer;
}
.sound:has(.seek:focus-visible) {
    outline: 2px solid var(--link);
    outline-offset: 2px;
}
.range {
    position: absolute;
    top: 0;
    bottom: 0;
    padding: 0;
    border: 1px solid var(--doubt);
    background: rgba(244, 211, 94, 0.12);
}
div.range {
    pointer-events: none;
}
button.range {
    cursor: pointer;
}
.range.active {
    border: 2px solid var(--bright);
    background: rgba(244, 211, 94, 0.26);
}
.numbers {
    position: relative;
    height: 16px;
    overflow: hidden;
}
.numbers span {
    position: absolute;
    top: 0;
    padding-left: 4px;
    border-left: 1px solid var(--line);
    font: 12px/16px var(--mono);
    color: var(--soft);
}
</style>
