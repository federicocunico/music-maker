<script setup lang="ts">
/** A labelled bar. Without a value it moves to and fro: busy, for an unknown time. */
import { computed } from "vue";

const props = defineProps<{
    label: string;
    /** 0 to 1, or null when it cannot be known. */
    value: number | null;
    note?: string;
    slim?: boolean;
}>();
const percent = computed(() => (props.value === null ? null : Math.round(100 * Math.min(Math.max(props.value, 0), 1))));
</script>

<template>
    <div class="progress" :class="{ slim }">
        <div v-if="!slim" class="row words">
            <span>{{ label }}</span>
            <span class="mono soft">{{ note }}</span>
        </div>
        <div
            class="track"
            role="progressbar"
            :aria-label="label"
            aria-valuemin="0"
            aria-valuemax="100"
            :aria-valuenow="percent ?? undefined"
            :aria-valuetext="note || undefined"
        >
            <div v-if="percent === null" class="busy" />
            <div v-else class="fill" :style="{ width: `${percent}%` }" />
        </div>
    </div>
</template>

<style scoped>
.progress {
    display: flex;
    flex-direction: column;
    gap: 6px;
}
.words {
    justify-content: space-between;
    gap: 12px;
}
.track {
    position: relative;
    height: 8px;
    border-radius: 4px;
    background: var(--raised);
    overflow: hidden;
}
.slim .track {
    height: 4px;
}
.fill {
    height: 100%;
    background: var(--primary);
    transition: width 0.4s ease-out;
}
.busy {
    position: absolute;
    top: 0;
    bottom: 0;
    width: 30%;
    background: var(--primary);
    animation: busy 1.4s ease-in-out infinite alternate;
}
@keyframes busy {
    from {
        left: 0;
    }
    to {
        left: 70%;
    }
}
@media (prefers-reduced-motion: reduce) {
    .fill {
        transition: none;
    }
    .busy {
        animation: none;
        left: 0;
        width: 100%;
        opacity: 0.5;
    }
}
</style>
