<script setup lang="ts">
/** Volumes of the recording and of the tab, side by side. Solo works across both. A sheet has only the tab. */
import { computed } from "vue";

export interface Channel {
    id: string;
    name: string;
    color: string;
    volume: number;
    solo: boolean;
    mute: boolean;
}

const props = defineProps<{
    recording: Channel[];
    tab: Channel[];
    loading: string[];
    /** The part that "Only" compares with the recording. */
    part: string;
    only: boolean;
}>();
const emit = defineEmits<{ only: [on: boolean] }>();

const groups = computed(() =>
    props.recording.length
        ? [
              { name: "Recording", list: props.recording },
              { name: "Tab, played by the computer", list: props.tab },
          ]
        : [{ name: "Played by the computer", list: props.tab }],
);
const silent = (c: Channel, all: Channel[]) => c.mute || (!c.solo && all.some((x) => x.solo));
</script>

<template>
    <aside aria-label="Mixer">
        <button type="button" class="button only" :aria-pressed="only" :title="part" @click="emit('only', !only)">
            {{ recording.length ? "Compare" : "Play" }} <span class="part">{{ part }}</span> only
        </button>
        <template v-for="group in groups" :key="group.name">
            <h3>{{ group.name }}</h3>
            <ul>
                <li v-for="c in group.list" :key="c.id" :class="{ dim: silent(c, [...recording, ...tab]) }">
                    <span class="color" :style="{ background: c.color }" />
                    <span class="name" :title="c.name" :aria-busy="loading.includes(c.id)">{{ c.name }}{{ loading.includes(c.id) ? " …" : "" }}</span>
                    <button type="button" :aria-pressed="c.solo" :aria-label="`Solo ${c.name}, ${group.name}`" title="Hear only this" @click="c.solo = !c.solo">S</button>
                    <button type="button" :aria-pressed="c.mute" :aria-label="`Mute ${c.name}, ${group.name}`" title="Silence this" @click="c.mute = !c.mute">M</button>
                    <input v-model.number="c.volume" type="range" min="0" max="100" :aria-label="`Volume of ${c.name}, ${group.name}`" />
                </li>
            </ul>
        </template>
    </aside>
</template>

<style scoped>
aside {
    display: flex;
    flex-direction: column;
    gap: 14px;
    padding: 20px 20px 24px 28px;
    overflow-y: auto;
}
h3 {
    font-size: 14px;
    color: var(--soft);
}
ul {
    display: flex;
    flex-direction: column;
    gap: 6px;
}
li {
    display: grid;
    grid-template-columns: 10px minmax(0, 1fr) auto auto;
    align-items: center;
    gap: 2px 8px;
}
.color {
    width: 10px;
    height: 10px;
    border-radius: 2px;
}
/* A name can be as long as the sheet has it; the whole of it is in the title. */
.name,
.part {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}
.name {
    font-size: 14px;
    color: var(--bright);
}
.only {
    display: flex;
    justify-content: center;
    gap: 0.3em;
}
.dim .name {
    color: var(--soft);
}
.dim .color {
    opacity: 0.5;
}
li button {
    width: 28px;
    height: 28px;
    padding: 0;
    border-radius: 4px;
    border: 1px solid var(--line);
    background: transparent;
    color: var(--text);
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
}
li button[aria-pressed="true"] {
    background: var(--bright);
    border-color: var(--bright);
    color: var(--bg);
}
input {
    grid-column: 2 / -1;
    width: 100%;
    margin: 0;
    accent-color: var(--link);
}
</style>
