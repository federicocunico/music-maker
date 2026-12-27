<script setup lang="ts">
/** The line of the sheet that the bar was read from, to compare it with the tab. */
import { computed, nextTick, ref, watch } from "vue";
import { api, type Place } from "../api.ts";
import SheetStrip from "../components/SheetStrip.vue";

const props = defineProps<{
    song: string;
    pages: { width: number; height: number }[];
    places: Place[];
    /** The printed bar, from 0; null for one that is only in the tab. */
    bar: number | null;
    /** The number of the bar in the tab. */
    number: number;
    /** The part that is shown. */
    track: string;
    name: string;
}>();
const HIDDEN = "music-maker.sheet-hidden";
const hidden = ref(localStorage.getItem(HIDDEN) === "yes");
watch(hidden, (now) => localStorage.setItem(HIDDEN, now ? "yes" : "no"));

/** The line stays when the cursor is on a bar that was added. */
const last = ref(0);
watch(
    () => props.bar,
    (bar) => (last.value = bar ?? last.value),
    { immediate: true },
);
const place = computed<Place | undefined>(() => props.places[last.value]);
const system = computed(() => {
    const p = place.value;
    const page = p && props.pages[p.page - 1];
    return p && page && { page: p.page, width: page.width, top: p.top, bottom: p.bottom };
});
const share = (part: number, whole: number) => `${(100 * part) / whole}%`;
const mark = computed(() => {
    const [p, s] = [place.value, system.value];
    return props.bar === null || !p || !s ? null : { left: share(p.x0, s.width), width: share(p.x1 - p.x0, s.width) };
});

// A line with many staves is higher than its place: what is seen are those of the shown part.
const box = ref<HTMLElement>();
watch(
    [() => system.value?.page, () => system.value?.top, () => props.track, hidden],
    async () => {
        await nextTick();
        const [view, p, s] = [box.value, place.value, system.value];
        const heights = p?.tracks[props.track];
        if (view && s && heights) {
            const scale = view.scrollHeight / (s.bottom - s.top);
            view.scrollTop = ((heights[0] + heights[1]) / 2 - s.top) * scale - view.clientHeight / 2;
        }
    },
    { immediate: true },
);

/** The next line is there before the music reaches it. */
watch(
    system,
    (now) => {
        const next = props.places.slice(last.value).find((p) => p.page !== place.value?.page || p.top !== place.value?.top);
        if (now && next && !hidden.value) {
            new Image().src = api.sheetUrl(props.song, next.page, { top: next.top, bottom: next.bottom });
        }
    },
    { immediate: true },
);
/** The tab has other numbers than the sheet once a bar is added or deleted. */
const words = computed(() =>
    props.bar === null ? `Bar ${props.number} was added here and is not on the sheet` : `Bar ${place.value?.number} on the sheet, page ${place.value?.page}`,
);
</script>

<template>
    <section v-if="system" class="sheet" aria-label="The sheet">
        <div class="head">
            <span>{{ words }}</span>
            <button type="button" :aria-expanded="!hidden" @click="hidden = !hidden">{{ hidden ? "Show the sheet" : "Hide the sheet" }}</button>
        </div>
        <!-- It can be scrolled with the keys too, which then do nothing to the tab. -->
        <div v-if="!hidden" ref="box" class="box" data-reading tabindex="0" role="group" :aria-label="`${words}. ${name} is in view.`">
            <div class="whole" :style="{ '--shape': system.width / (system.bottom - system.top) }">
                <SheetStrip :song="song" :page="system.page" :top="system.top" :bottom="system.bottom" :width="system.width" :alt="words">
                    <div v-if="mark" class="mark" :style="mark" />
                </SheetStrip>
            </div>
        </div>
    </section>
</template>

<style scoped>
.sheet {
    /* Of the column with the tab, which says how high it is. */
    --most: 42cqh;
    flex: 0 0 auto;
    max-height: var(--most);
    display: flex;
    flex-direction: column;
    border-bottom: 1px solid #d7dbe2;
}
.head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 4px 20px;
    font-size: 13px;
}
.head button {
    min-height: 28px;
    padding: 0 8px;
    border: 0;
    border-radius: 4px;
    background: transparent;
    color: var(--primary);
    font-size: 13px;
    cursor: pointer;
}
.head button:hover {
    background: #e3e6ec;
}
.head button:focus-visible,
.box:focus-visible {
    outline-color: var(--primary);
    outline-offset: -2px;
}
.box {
    min-height: 0;
    overflow-y: auto;
    background: #fff;
    /* A new line comes at once, not by travelling over the old one. */
    scroll-behavior: auto;
}
/* All of the line is seen at once. Where that takes less than two thirds
 * of the width, its notes would be too small: then it has all the width and is scrolled. */
.whole {
    --fit: calc((var(--most) - 38px) * var(--shape));
    width: min(100%, max(var(--fit), (64% - var(--fit)) * 9999));
    margin: 0 auto;
}
.mark {
    position: absolute;
    top: 0;
    bottom: 0;
    border: 2px solid var(--primary);
    border-radius: 3px;
    background: rgba(244, 211, 94, 0.22);
    mix-blend-mode: multiply;
}
</style>
