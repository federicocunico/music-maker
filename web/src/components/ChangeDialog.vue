<script setup lang="ts">
/** What changing an earlier answer means. Nothing happens before the user confirms. */
import type { Checkpoint, Consequences } from "../api.ts";
import { roughly } from "../common.ts";
import ModalDialog from "./ModalDialog.vue";

const props = defineProps<{ checkpoint: Checkpoint; result: Consequences }>();
const emit = defineEmits<{ close: []; confirm: [] }>();
const listens = props.result.stages.some((s) => s.again && s.name.startsWith("notes_"));
const note = (s: Consequences["stages"][number]) => (!s.again ? "kept" : s.asks ? "done again; you may be asked again" : "done again");
</script>

<template>
    <ModalDialog :title="`Change the ${checkpoint}?`" @close="emit('close')">
        <p v-if="listens">The song is transcribed again for these instruments. This takes {{ roughly(result.seconds) }}.</p>
        <p v-else-if="checkpoint === 'tracks'">The tab is written again. The pages are not read again, so this takes {{ roughly(result.seconds) }}.</p>
        <p v-else>The tab is written again. The recording is not transcribed again, so this takes {{ roughly(result.seconds) }}.</p>
        <ul>
            <li v-for="s in result.stages" :key="s.name" :class="{ again: s.again }">
                <span>{{ s.title }}</span><span class="small">{{ note(s) }}</span>
            </li>
        </ul>
        <p v-if="result.edited">
            <strong>Your edited tabs are safe.</strong> They stay in the list of versions, and you choose which one to open. Edits are not
            copied into the new tab.
        </p>
        <template #actions>
            <button type="button" class="button" @click="emit('close')">Keep the old answer</button>
            <button type="button" class="button primary" @click="emit('confirm')">Change and continue</button>
        </template>
    </ModalDialog>
</template>

<style scoped>
ul {
    border-bottom: 1px solid var(--line);
}
li {
    display: grid;
    grid-template-columns: 1fr auto;
    gap: 16px;
    padding: 7px 0;
    border-top: 1px solid var(--line);
    color: var(--soft);
}
li.again {
    color: var(--bright);
}
li.again .small {
    color: var(--doubt);
}
</style>
