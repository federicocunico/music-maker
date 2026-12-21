<script setup lang="ts">
import { onMounted, ref, useId } from "vue";

defineProps<{ title: string }>();
const emit = defineEmits<{ close: [] }>();
const dialog = ref<HTMLDialogElement>();
const label = useId();
onMounted(() => dialog.value?.showModal());
</script>

<template>
    <dialog ref="dialog" :aria-labelledby="label" @close="emit('close')" @cancel.prevent="emit('close')">
        <h2 :id="label">{{ title }}</h2>
        <slot />
        <div class="row actions"><slot name="actions" /></div>
    </dialog>
</template>

<style scoped>
dialog {
    width: min(620px, calc(100vw - 40px));
    max-height: calc(100vh - 40px);
    overflow: auto;
    padding: 28px;
    border-radius: 8px;
    background: var(--card);
    color: var(--text);
    border: 1px solid var(--line);
}
dialog[open] {
    display: flex;
    flex-direction: column;
    gap: 20px;
}
dialog::backdrop {
    background: rgba(5, 7, 10, 0.72);
}
.actions {
    justify-content: flex-end;
}
</style>
