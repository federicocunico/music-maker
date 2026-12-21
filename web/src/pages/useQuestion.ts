/** Loads a question, keeps the answer being prepared, and saves it. */
import { computed, type Ref, ref, shallowRef } from "vue";
import { type AnswerView, api, type Checkpoint, type Consequences, type Question, type Song } from "../api.ts";

export function useQuestion<V>(song: Song, checkpoint: Checkpoint, answered: () => void) {
    const question = shallowRef<Question<V> | null>(null);
    const value = shallowRef<V | null>(null) as Ref<V | null>;
    const view = shallowRef<AnswerView<V> | null>(null);
    const error = ref("");
    const busy = ref(false);
    const consequences = shallowRef<Consequences | null>(null);
    /** Changes are tried one after the other, so that quick clicks build on each other. */
    let queue: Promise<void> = Promise.resolve();

    async function load() {
        try {
            question.value = await api.question<V>(song.id, checkpoint);
            value.value = question.value.value;
            view.value = question.value;
        } catch (e) {
            error.value = (e as Error).message;
        }
    }
    const loaded = load();

    /** Try an answer on the server. An answer that does not work is not taken. */
    function change(edit: (now: V) => V, ...commands: string[]): Promise<void> {
        queue = queue.then(async () => {
            try {
                const result = await api.change<V>(song.id, checkpoint, edit(value.value!), commands);
                value.value = result.value;
                view.value = result;
                error.value = "";
            } catch (e) {
                error.value = (e as Error).message;
            }
        });
        return queue;
    }

    /** The same commands as in the terminal. */
    const run = (...commands: string[]) => change((now) => now, ...commands);

    const changed = computed(() => JSON.stringify(value.value) !== JSON.stringify(question.value?.value));

    /** Ask first when finished work would be done again. */
    async function confirm() {
        busy.value = true;
        await queue;
        try {
            const result = await api.consequences(song.id, checkpoint, value.value);
            if (result.again) {
                consequences.value = result;
            } else {
                await save();
            }
        } catch (e) {
            error.value = (e as Error).message;
        }
        busy.value = false;
    }

    async function save() {
        consequences.value = null;
        try {
            await api.answer(song.id, checkpoint, value.value);
            answered();
        } catch (e) {
            error.value = (e as Error).message;
        }
    }

    return { question, value, view, error, busy, consequences, loaded, change, run, changed, confirm, save };
}
