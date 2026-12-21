<script setup lang="ts">
/** Volumes of the recording and of the tab, side by side. Solo works across both. */
export interface Channel {
    id: string;
    name: string;
    color: string;
    volume: number;
    solo: boolean;
    mute: boolean;
}

defineProps<{
    recording: Channel[];
    tab: Channel[];
    loading: string[];
    /** The part that "Only" compares with the recording. */
    part: string;
    only: boolean;
}>();
const emit = defineEmits<{ only: [on: boolean] }>();

const silent = (c: Channel, all: Channel[]) => c.mute || (!c.solo && all.some((x) => x.solo));
</script>

<template>
    <aside aria-label="Mixer">
        <button type="button" class="button" :aria-pressed="only" @click="emit('only', !only)">Compare {{ part }} only</button>
        <template v-for="group in [{ name: 'Recording', list: recording }, { name: 'Tab, played by the computer', list: tab }]" :key="group.name">
            <h3>{{ group.name }}</h3>
            <ul>
                <li v-for="c in group.list" :key="c.id" :class="{ dim: silent(c, [...recording, ...tab]) }">
                    <span class="color" :style="{ background: c.color }" />
                    <span class="name" :aria-busy="loading.includes(c.id)">{{ c.name }}{{ loading.includes(c.id) ? " …" : "" }}</span>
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
    grid-template-columns: 10px 1fr auto auto;
    align-items: center;
    gap: 2px 8px;
}
.color {
    width: 10px;
    height: 10px;
    border-radius: 2px;
}
.name {
    font-size: 14px;
    color: var(--bright);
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
