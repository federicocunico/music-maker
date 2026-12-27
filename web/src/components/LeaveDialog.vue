<script setup lang="ts">
/** Changes would be lost. The slot says which. */
import ModalDialog from "./ModalDialog.vue";

const emit = defineEmits<{ leave: []; stay: [] }>();
</script>

<template>
    <ModalDialog title="Leave without saving?" @close="emit('stay')">
        <p><slot /></p>
        <template #actions>
            <button type="button" class="button" @click="emit('leave')">Leave</button>
            <button type="button" class="button primary" @click="emit('stay')">Stay here</button>
        </template>
    </ModalDialog>
</template>
