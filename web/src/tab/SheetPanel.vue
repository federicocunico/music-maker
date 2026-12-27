<script setup lang="ts">
/** The places of a sheet that were not clear, one by one, and what was taken for what it does not say. */
import { computed, nextTick, ref } from "vue";
import type { Assumed, SheetDoubt } from "../api.ts";
import type { Session } from "../review/session.ts";
import { placeText } from "./words.ts";

const props = defineProps<{ session: Session; assumed: Assumed[]; repeats: boolean }>();
const emit = defineEmits<{ hear: [] }>();

const QUESTIONS: Record<SheetDoubt["reason"], string> = {
    length: "Is the rhythm of this bar right?",
    disagree: "Is this the right note?",
    sign: "Does a sign mean something else here?",
    drum: "Is this the right drum?",
    estimated: "Is this rhythm right?",
    staves: "Is this the right track?",
    string: "Is this note right?",
    page: "Is something missing here?",
    bars: "Is a bar missing or too many here?",
};

const doubts = computed(() => (props.session.state.revision < 0 ? [] : props.session.doubtsInOrder()));
const at = computed(() => doubts.value.findIndex((d) => d.id === props.session.state.selected));
const doubt = computed<SheetDoubt | null>(() => doubts.value[at.value] ?? null);
const here = computed(() => props.session.state.tracks[props.session.state.track]);
const place = computed(() => {
    const { bar, tick } = doubt.value!;
    const { timeSignatureDenominator } = props.session.score.masterBars[bar];
    return `${here.value.name}, ${tick === null ? `bar ${bar + 1}` : placeText(bar, tick, timeSignatureDenominator).toLowerCase()}`;
});
/** The button goes with the last doubt, so what says that none is left takes the focus. */
const none = ref<HTMLElement>();
async function accept(it: SheetDoubt) {
    props.session.acceptDoubt(it);
    await nextTick();
    none.value?.focus();
}
const further = computed(() => (props.session.state.revision < 0 ? "" : props.session.further()));
</script>

<template>
    <div class="check">
        <div class="row steps">
            <span class="small">
                <template v-if="doubt">{{ at + 1 }} of </template><strong>{{ doubts.length }}</strong> {{ doubts.length === 1 ? "place" : "places" }} to check
            </span>
            <button type="button" class="button" :disabled="!doubts.length" @click="session.step(-1)">Previous</button>
            <button type="button" class="button" :disabled="!doubts.length" @click="session.step(1)">Next</button>
        </div>

        <!-- The next one is read out when it takes the place of the last. -->
        <section class="stack" aria-label="The place to check">
            <div class="stack" aria-live="polite" aria-atomic="true">
                <template v-if="doubt">
                    <h2>{{ QUESTIONS[doubt.reason] ?? "Is this right?" }}</h2>
                    <p class="small">{{ place }}. {{ doubt.text }}</p>
                </template>
                <p v-else-if="doubts.length" class="small">These places were not clear on the sheet. Step through them with Next: the sheet moves along, so you can compare.</p>
                <p v-else ref="none" class="small" tabindex="-1">Nothing left to check.</p>
            </div>
            <template v-if="doubt">
                <div class="row"><button type="button" class="button primary" @click="accept(doubt)">It is right</button></div>
                <p class="small soft">Compare it with the sheet above the tab. If it is wrong, correct the bar: then it leaves this list too.</p>
                <div><button type="button" class="button quiet hear" @click="emit('hear')">Hear this bar again and again</button></div>
            </template>
        </section>

        <section v-if="assumed.length">
            <h3>Not printed on the sheet</h3>
            <ul>
                <li v-for="a in assumed" :key="a.text" class="small">{{ a.text }}</li>
            </ul>
        </section>
        <section v-if="repeats || further">
            <h3>Good to know</h3>
            <p v-if="repeats" class="small">Repeated bars are played once here. Guitar Pro plays them as the sheet says.</p>
            <p v-if="further" class="small">{{ here.name }} has {{ further }}. You hear it and it is exported, but it can only be changed in Guitar Pro.</p>
        </section>
    </div>
</template>

<style scoped>
.check {
    display: flex;
    flex-direction: column;
    gap: 18px;
}
.steps span {
    flex: 1 1 auto;
}
h2 {
    font-size: 22px;
}
.hear {
    padding: 0;
}
h3 {
    font-size: 14px;
    color: var(--soft);
    margin-bottom: 6px;
}
li {
    padding: 8px 0;
    border-top: 1px solid var(--line);
}
section > p + p {
    margin-top: 8px;
}
</style>
