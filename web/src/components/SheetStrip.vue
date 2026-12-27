<script setup lang="ts">
/** What a sheet shows between two heights of a page, as wide as there is room. In the slot goes what
 * is drawn over it, placed in shares of its size. */
import { ref, watch } from "vue";
import { api } from "../api.ts";

const props = defineProps<{
    song: string;
    /** From 1; the heights are in points from its top. */
    page: number;
    top: number;
    bottom: number;
    /** Points; that of an A4 page when it is not known. */
    width?: number;
    alt: string;
    lazy?: boolean;
}>();
const failed = ref(false);
watch(
    () => [props.page, props.top, props.bottom],
    () => (failed.value = false),
);
</script>

<template>
    <div class="strip">
        <!-- The size gives it its shape before it is there. -->
        <!-- "loading" comes first: some browsers begin with the address as soon as they have it. -->
        <img
            :loading="lazy ? 'lazy' : undefined"
            :src="api.sheetUrl(song, page, { top, bottom })"
            :alt="alt"
            :width="Math.round(width ?? 595)"
            :height="Math.round(bottom - top)"
            @error="failed = true"
        />
        <slot />
        <p v-if="failed" role="alert" class="small">This line could not be drawn.</p>
    </div>
</template>

<style scoped>
.strip {
    position: relative;
    background: #fff;
    color: var(--ink);
}
img {
    display: block;
    width: 100%;
    height: auto;
}
p {
    position: absolute;
    inset: 8px;
}
</style>
