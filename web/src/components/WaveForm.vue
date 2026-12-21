<script setup lang="ts">
/** The loudness of one recording, mirrored, filling its box. */
import { computed, ref, watch } from "vue";
import { api } from "../api.ts";

const props = withDefaults(
    defineProps<{
        song: string;
        stem: string;
        color?: string;
        height?: number;
        start?: number;
        end?: number;
        points?: number;
        /** The loudest level to draw; the loudest of this picture when missing. */
        top?: number;
    }>(),
    { color: "#66738a", height: 40, points: 600 },
);

const data = ref<number[]>([]);
watch(
    () => [props.song, props.stem, props.start, props.end] as const,
    async ([song, stem, start, end]) => {
        const found = await api.peaks(song, stem, props.points, start ?? 0, end).catch(() => []);
        if (props.stem === stem && props.start === start && props.end === end) {
            data.value = found;
        }
    },
    { immediate: true },
);

const path = computed(() => {
    const top = props.top ?? Math.max(0.02, ...data.value);
    const size = data.value.map((v) => 48 * Math.min(1, v / top) ** 0.8);
    const up = size.map((s, i) => `${i} ${(50 - s).toFixed(1)}`);
    const down = size.map((s, i) => `${i} ${(50 + s).toFixed(1)}`).reverse();
    return data.value.length ? `M${[...up, ...down].join("L")}Z` : "";
});
</script>

<template>
    <svg
        class="wave"
        :viewBox="`0 0 ${Math.max(1, data.length - 1)} 100`"
        preserveAspectRatio="none"
        aria-hidden="true"
        :style="{ height: `${height}px` }"
    >
        <path :fill="color" :d="path" />
    </svg>
</template>

<style scoped>
.wave {
    display: block;
    width: 100%;
}
</style>
