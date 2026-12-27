<script setup lang="ts">
/** The bottom of every question: what happens next, and the button that does it. */
import { computed } from "vue";
import type { Checkpoint, Consequences, Song } from "../api.ts";
import ChangeDialog from "./ChangeDialog.vue";

const props = defineProps<{
    song: Song;
    checkpoint: Checkpoint;
    label: string;
    text: string;
    error: string;
    busy: boolean;
    /** This question was already answered. */
    confirmed: boolean;
    changed: boolean;
    consequences: Consequences | null;
}>();
const emit = defineEmits<{ confirm: []; save: []; close: [] }>();
const active = computed(() => props.song.job?.active ?? false);
const settled = computed(() => props.song.ready && !props.changed);
</script>

<template>
    <footer class="bar">
        <div class="small soft">
            <span v-if="error" role="alert" class="problem">{{ error }}</span>
            <span v-else-if="active">A run is in progress. Stop it in {{ song.source === "sheet" ? "Reading" : "Listen" }} to change this answer.</span>
            <span v-else-if="settled">This is the answer in use. Change something to write the tab again.</span>
            <span v-else>{{ text }}</span>
        </div>
        <button type="button" class="button primary" :disabled="busy || active || settled" @click="emit('confirm')">{{ label }}</button>
    </footer>
    <ChangeDialog v-if="consequences" :checkpoint="checkpoint" :result="consequences" @close="emit('close')" @confirm="emit('save')" />
</template>

<style scoped>
.problem {
    color: var(--danger);
}
</style>
