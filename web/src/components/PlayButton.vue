<script setup lang="ts">
defineProps<{ name: string; on: boolean; busy?: boolean; color?: string }>();
</script>

<template>
    <button
        type="button"
        class="play"
        :class="{ on, busy }"
        :style="{ '--color': color ?? 'var(--bright)' }"
        :aria-label="`${on ? 'Pause' : 'Play'} ${name}`"
        :aria-busy="busy"
    >
        <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true" fill="currentColor">
            <path :d="on ? 'M2 1h4v12H2zM8 1h4v12H8z' : 'M3 1l10 6-10 6z'" />
        </svg>
    </button>
</template>

<style scoped>
.play {
    width: 40px;
    height: 40px;
    flex: none;
    padding: 0;
    border-radius: 50%;
    display: grid;
    place-items: center;
    cursor: pointer;
    background: var(--raised);
    color: var(--color);
    border: 1px solid var(--line);
}
.play:hover {
    border-color: var(--color);
}
.play.on {
    background: var(--color);
    color: var(--bg);
    border-color: var(--color);
}
.play.busy {
    animation: wait 0.8s ease-in-out infinite alternate;
}
@keyframes wait {
    to {
        opacity: 0.35;
    }
}
</style>
