<script setup lang="ts">
/**
 * One part of the tab on paper. alphaTab draws the notes; the marks under them,
 * the cursor and the playing line are drawn here from the places it reports.
 */
import * as alphaTab from "@coderline/alphatab";
import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from "vue";
import { caretYOnLines } from "../editor/caret-geometry.ts";
import type { SheetDoubt } from "../api.ts";
import { type Beat, type Note, type Score, staffOf } from "../review/notes.ts";
import type { Session } from "../review/session.ts";

interface Box {
    x: number;
    y: number;
    w: number;
    h: number;
}

const props = defineProps<{
    session: Session | null;
    /** Where the sound is, in seconds. */
    position: number;
    playing: boolean;
    /** Bars that are repeated or selected. */
    range: { first: number; last: number } | null;
    label: string;
}>();
const emit = defineEmits<{ pick: [beat: Beat, note: Note | null, string: number | undefined, extend: boolean] }>();

const scroller = ref<HTMLElement>();
const sheet = ref<HTMLElement>();
const target = ref<HTMLElement>();
const drawn = ref(0);
const failed = ref("");
const api = shallowRef<alphaTab.AlphaTabApi>();

onMounted(() => {
    const settings = new alphaTab.Settings();
    settings.core.engine = "svg";
    settings.core.includeNoteBounds = true;
    settings.core.fontDirectory = "/font/";
    settings.player.playerMode = alphaTab.PlayerMode.Disabled;
    settings.display.padding = [0, 0];
    settings.notation.rhythmMode = alphaTab.TabRhythmMode.ShowWithBars;
    for (const element of ["ScoreTitle", "ScoreSubTitle", "ScoreArtist", "ScoreAlbum", "ScoreWords", "ScoreMusic", "ScoreWordsAndMusic", "ScoreCopyright", "TrackNames"] as const) {
        settings.notation.elements.set(alphaTab.NotationElement[element], false);
    }
    const it = new alphaTab.AlphaTabApi(target.value!, settings);
    it.postRenderFinished.on(() => drawn.value++);
    it.error.on((e) => (failed.value = e.message));
    api.value = it;
});
onUnmounted(() => api.value?.destroy());

function draw(score: Score, track: number): void {
    const it = api.value!;
    const profile = score.tracks[track].staves[0].tuning.length ? alphaTab.StaveProfile.Tab : alphaTab.StaveProfile.Score;
    if (it.settings.display.staveProfile !== profile) {
        it.settings.display.staveProfile = profile;
        it.updateSettings();
    }
    failed.value = "";
    it.renderScore(score, [track]);
}
defineExpose({ draw, api, focus: () => scroller.value?.focus({ preventScroll: true }) });

// --- places ---

const lookup = () => (drawn.value ? (api.value?.renderer.boundsLookup ?? null) : null);
const style = (b: Box) => ({ transform: `translate(${b.x}px, ${b.y}px)`, width: `${b.w}px`, height: `${b.h}px` });

function noteBox(note: Note): Box | null {
    const bounds = lookup()?.findBeat(note.beat);
    const head = bounds?.notes?.find((n) => n.note === note)?.noteHeadBounds;
    return head ? { x: head.x - 4, y: head.y - 2, w: head.w + 8, h: head.h + 4 } : null;
}

/** Where a doubt about a sheet is: its beat, or the whole bar. */
function doubtBox({ bar, tick }: SheetDoubt): Box | null {
    const places = lookup()?.findMasterBarByIndex(bar);
    const there = tick !== null && places?.bars.flatMap((b) => b.beats).find((b) => Math.abs(b.beat.playbackStart - tick) < 2);
    if (!there) {
        return places?.realBounds ?? null;
    }
    const { y, h } = places!.lineAlignedBounds;
    return { x: there.onNotesX - 13, y: y - 14, w: 26, h: h + 28 };
}

const marks = computed(() => {
    void drawn.value;
    const { session } = props;
    if (!session || !lookup()) {
        return [];
    }
    const { selected } = session.state;
    const notes = session.marksHere().map((mark) => {
        const note = session.noteOf(mark);
        return { id: mark.id, box: note && noteBox(note), whole: false };
    });
    const places = session.doubtsHere().map((doubt) => ({ id: doubt.id, box: doubtBox(doubt), whole: doubt.tick === null }));
    return [...notes, ...places].flatMap(({ id, box, whole }) => (box ? [{ id, box, whole, selected: id === selected }] : []));
});

/** Bars of the range, one box per line of the page. */
const bands = computed(() => {
    const places = lookup();
    const lines = new Map<number, Box>();
    if (props.range && places) {
        for (let i = props.range.first; i <= props.range.last; i++) {
            const b = places.findMasterBarByIndex(i)?.realBounds;
            if (b) {
                const line = lines.get(b.y);
                lines.set(b.y, line ? { ...line, w: b.x + b.w - line.x } : { x: b.x, y: b.y, w: b.w, h: b.h });
            }
        }
    }
    return [...lines.values()];
});

/** The edit cursor: a frame on one string, or around the whole beat for other parts. */
const caret = computed<Box | null>(() => {
    const { session } = props;
    const places = lookup();
    if (!session || !places || session.state.revision < 0) {
        return null;
    }
    const r = session.controller.cursor.resolve();
    const beat = r && places.findBeat(r.beat);
    const lines = beat?.barBounds.masterBarBounds.lineAlignedBounds;
    if (!beat || !lines) {
        return null;
    }
    const strings = r.bar.staff.tuning.length;
    if (strings) {
        const y = caretYOnLines(lines, strings, session.state.string);
        return { x: beat.onNotesX - 10, y: y - 9, w: 20, h: 18 };
    }
    return (r.note && noteBox(r.note)) ?? { x: beat.onNotesX - 10, y: lines.y - 4, w: 20, h: lines.h + 8 };
});

/** For every bar: where its beats are, to move the playing line between them. */
const track = computed(() => {
    const places = lookup();
    const { session } = props;
    if (!places || !session) {
        return [];
    }
    const { bars } = staffOf(session.score, session.state.track);
    return bars.map((bar, i) => {
        const b = places.findMasterBarByIndex(i);
        if (!b) {
            return null;
        }
        // Of every voice and staff, in time: each moment once, and never back towards the left.
        const stops: (readonly [number, number])[] = [];
        for (const { beat, onNotesX } of b.bars.flatMap((x) => x.beats).sort((x, y) => x.beat.playbackStart - y.beat.playbackStart)) {
            const last = stops[stops.length - 1];
            if (!last || (beat.playbackStart > last[0] && onNotesX > last[1])) {
                stops.push([beat.playbackStart, onNotesX]);
            }
        }
        const end = bar.masterBar.calculateDuration();
        return { box: b.realBounds, stops: [...(stops.length ? stops : [[0, b.realBounds.x] as const]), [end, b.realBounds.x + b.realBounds.w] as const] };
    });
});
const line = computed<Box | null>(() => {
    const { session } = props;
    if (!session || !track.value.length) {
        return null;
    }
    const { bar, tick } = session.placeAt(props.position);
    const place = track.value[bar];
    if (!place) {
        return null;
    }
    const after = Math.max(1, place.stops.findIndex(([t]) => t > tick));
    const [t0, x0] = place.stops[after - 1];
    const [t1, x1] = place.stops[after];
    return { x: x0 + ((x1 - x0) * (tick - t0)) / (t1 - t0) - 1, y: place.box.y, w: 2, h: place.box.h };
});

// --- keeping the place in view ---

function show(box: Box | null, smooth: boolean): void {
    const view = scroller.value;
    if (!box || !view) {
        return;
    }
    const top = box.y + sheet.value!.offsetTop;
    if (top < view.scrollTop + 10 || top + box.h > view.scrollTop + view.clientHeight - 10) {
        view.scrollTo({ top: Math.max(0, top - 60), behavior: smooth ? "smooth" : "auto" });
    }
}
watch(caret, (box) => !props.playing && show(box, false), { flush: "post" });
watch(
    () => line.value?.y,
    () => props.playing && show(line.value, true),
    { flush: "post" },
);

// --- mouse ---

function click(e: MouseEvent): void {
    const places = lookup();
    const { session } = props;
    if (!places || !session || !sheet.value) {
        return;
    }
    const at = sheet.value.getBoundingClientRect();
    const [x, y] = [e.clientX - at.x, e.clientY - at.y];
    const near = places.getBeatAtPos(x, y);
    if (!near) {
        return;
    }
    // Voices and staves that are only read here can be clicked too: the page then says why nothing changes them.
    const beats = places.findBeat(near)!.barBounds.masterBarBounds.bars.flatMap((bar) => bar.beats);
    const hit = (first: boolean, around: number) =>
        beats.find(
            (b) =>
                (b.beat === session.inFirstVoice(b.beat)) === first &&
                b.notes?.some(({ noteHeadBounds: head }) => Math.abs(x - head.x - head.w / 2) < head.w / 2 + around && Math.abs(y - head.y - head.h / 2) < head.h / 2 + around),
        );
    const read = !hit(true, 0) && hit(false, 5);
    if (read) {
        emit("pick", read.beat, null, undefined, e.shiftKey);
        return;
    }
    const beat = session.inFirstVoice(near);
    const strings = beat.voice.bar.staff.tuning.length;
    const lines = places.findBeat(beat)?.barBounds.masterBarBounds.lineAlignedBounds;
    let note = places.getNoteAtPos(beat, x, y);
    let string: number | undefined;
    if (strings && lines) {
        string = Math.min(strings, Math.max(1, strings - Math.round(((y - lines.y) / lines.h) * (strings - 1))));
        note = beat.getNoteOnString(string);
    } else if (!note && beat.notes.length) {
        // The nearest note of the chord is enough; heads are small.
        const near = (n: Note) => Math.abs((noteBox(n)?.y ?? Infinity) + 8 - y);
        note = beat.notes.reduce((a, b) => (near(b) < near(a) ? b : a));
    }
    emit("pick", beat, note, string, e.shiftKey);
}
</script>

<template>
    <div ref="scroller" class="paper" tabindex="0" role="application" :aria-label="label">
        <p v-if="failed" role="alert">This part could not be drawn: {{ failed }}</p>
        <div ref="sheet" class="sheet" @click="click" @mousedown.shift.prevent>
            <div class="layer">
                <div v-for="b in bands" :key="b.y" class="band" :style="style(b)" />
                <div v-for="m in marks" :key="m.id" class="doubt" :class="{ selected: m.selected, whole: m.whole }" :style="style(m.box)" />
            </div>
            <div ref="target" class="notes" />
            <div class="layer">
                <div v-if="caret" class="caret" :style="style(caret)" />
                <div v-if="line" class="line" :class="{ still: !playing }" :style="style(line)" />
            </div>
        </div>
    </div>
</template>

<style scoped>
.paper {
    position: relative; /* the places of what is in it are counted from here, to scroll to them */
    flex: 1 1 auto;
    min-height: 0;
    overflow-y: auto;
    padding: 18px 20px 40px;
    outline-offset: -3px;
}
.paper:focus-visible {
    outline-color: var(--primary);
}
.sheet {
    position: relative;
    cursor: pointer;
}
.notes {
    position: relative;
}
.layer {
    position: absolute;
    inset: 0;
    pointer-events: none;
}
.layer > div {
    position: absolute;
    left: 0;
    top: 0;
}
.band {
    background: rgba(77, 95, 227, 0.09);
    border-radius: 4px;
}
.doubt {
    background: #fff3bf;
    border: 1.5px dashed #7a4b00;
    border-radius: 8px;
}
/* A whole bar has notes to be read inside it. */
.doubt.whole {
    background: rgba(255, 243, 191, 0.5);
}
.doubt.selected {
    border: 2.5px solid var(--primary);
    background: #ffe98a;
}
.caret {
    border: 1.5px solid var(--primary);
    border-radius: 4px;
}
.line {
    background: var(--primary);
    will-change: transform;
}
.line.still {
    opacity: 0.25;
}
</style>
