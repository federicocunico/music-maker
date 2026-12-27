<script setup lang="ts">
/** The pages of a sheet, small, one beside the other. */
import { api } from "../api.ts";

defineProps<{ song: string; pages: number }>();
/** Pixels asked for; shown half as wide, to be sharp on every screen. */
const WIDTH = 360;
</script>

<template>
    <!-- With the keyboard it is scrolled once it has the focus. -->
    <ol tabindex="0" aria-label="Pages of the sheet">
        <li v-for="page in pages" :key="page">
            <!-- Only those in view are asked for: each is drawn by the server. -->
            <img loading="lazy" :src="api.sheetUrl(song, page, { width: WIDTH })" :alt="`Page ${page}`" :width="WIDTH / 2" />
            <span class="mono soft" aria-hidden="true">{{ page }}</span>
        </li>
    </ol>
</template>

<style scoped>
ol {
    display: flex;
    gap: 16px;
    padding-bottom: 8px;
    overflow-x: auto;
}
li {
    flex: none;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 6px;
}
img {
    /* The shape of a page until it is drawn, so that nothing moves then. */
    min-height: 240px;
    background: var(--paper);
    border-radius: 3px;
}
</style>
