<script setup lang="ts">
/** One instrument's waveform: click or drag to hear it from there, with a line where it is heard. */
import { computed } from "vue";
import { clock } from "../common.ts";
import { usePlayer } from "../playback/key.ts";
import WaveForm from "./WaveForm.vue";

const props = defineProps<{
    song: string;
    stem: string;
    name: string;
    /** Whether this is the instrument chosen for listening. */
    chosen: boolean;
    color?: string;
    height?: number;
}>();
const emit = defineEmits<{ play: [seconds: number] }>();

const player = usePlayer();
const at = computed(() => (props.chosen ? player.state.position : 0));
const play = (event: Event) => emit("play", Number((event.target as HTMLInputElement).value));
</script>

<template>
    <div class="stem">
        <WaveForm :song="song" :stem="stem" :color="color" :height="height" />
        <div v-if="chosen" class="head" :style="{ left: `${(100 * at) / player.duration}%` }" />
        <!-- A click that leaves the value as it was gives no input event. -->
        <input
            type="range"
            class="seek"
            min="0"
            :max="player.duration"
            step="0.05"
            :value="at"
            :aria-label="`Play ${name} from`"
            :aria-valuetext="clock(at)"
            @input="play"
            @click="play"
        />
    </div>
</template>

<style scoped>
.stem {
    position: relative;
}
.head {
    position: absolute;
    top: 0;
    bottom: 0;
    width: 2px;
    margin-left: -1px;
    background: var(--bright);
    pointer-events: none;
    z-index: 1;
}
.seek {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    margin: 0;
    opacity: 0;
    cursor: pointer;
    z-index: 2;
}
.stem:has(.seek:focus-visible) {
    outline: 2px solid var(--link);
    outline-offset: 2px;
}
</style>
