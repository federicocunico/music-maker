<script setup lang="ts">
/** How much of something is taken: the number first, and a bar that turns when little is left. */
import { computed } from "vue";

const props = defineProps<{ label: string; value: string; share: number; note?: string; low?: boolean }>();
const width = computed(() => `${100 * Math.min(Math.max(props.share, 0), 1)}%`);
</script>

<template>
    <div class="meter" :class="{ low }">
        <span class="small">{{ label }}</span>
        <strong>{{ value }}</strong>
        <div class="track" aria-hidden="true"><div :style="{ width }" /></div>
        <span class="soft small">{{ note }}</span>
    </div>
</template>

<style scoped>
.meter {
    display: flex;
    flex-direction: column;
    gap: 4px;
}
strong {
    font-size: 24px;
    line-height: 1.2;
    font-variant-numeric: tabular-nums;
}
.track {
    height: 8px;
    margin: 4px 0;
    border-radius: 4px;
    background: var(--raised);
    overflow: hidden;
}
.track div {
    height: 100%;
    background: var(--primary);
}
.low strong {
    color: var(--danger);
}
.low .track div {
    background: var(--danger);
}
</style>
