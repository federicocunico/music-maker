<script setup lang="ts">
/** The notes of the shown part along the song, where a song with a recording has its sound. */
import { computed } from "vue";
import type { Session } from "../review/session.ts";

const props = defineProps<{ session: Session | null; times: number[] | null }>();

const bars = computed(() => {
    const { session, times } = props;
    if (!session || !times || session.state.revision < 0) {
        return [];
    }
    const { score, state } = session;
    const { staves } = score.tracks[state.track];
    const counts = score.masterBars.map((_, i) => staves.flatMap((s) => s.bars[i].voices.flatMap((v) => v.beats.flatMap((b) => b.notes))).length);
    const most = Math.max(1, ...counts);
    const end = times[times.length - 1];
    return counts.map((n, i) => ({
        x: (1000 * times[i]) / end,
        w: (1000 * (times[i + 1] - times[i])) / end,
        h: n && 10 + (90 * n) / most,
        section: score.masterBars[i].section?.text || score.masterBars[i].section?.marker || "",
    }));
});
</script>

<template>
    <div class="band" aria-hidden="true">
        <svg viewBox="0 0 1000 100" preserveAspectRatio="none">
            <rect v-for="b in bars" :key="b.x" :x="b.x" :y="100 - b.h" :width="b.w * 0.86" :height="b.h" />
        </svg>
        <span v-for="b in bars.filter((b) => b.section)" :key="b.x" :style="{ left: `${b.x / 10}%` }">{{ b.section }}</span>
    </div>
</template>

<style scoped>
.band {
    position: relative;
    height: 52px;
    overflow: hidden;
}
svg {
    display: block;
    width: 100%;
    height: 100%;
}
rect {
    fill: var(--line);
}
span {
    position: absolute;
    top: 0;
    padding: 0 4px;
    border-left: 1px solid var(--soft);
    font-size: 12px;
    line-height: 16px;
    white-space: nowrap;
}
</style>
