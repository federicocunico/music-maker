<script setup lang="ts">
/** What someone who is not signed in sees: the sign-in, or the welcome of an invitation. */
import { onMounted, ref } from "vue";
import { api } from "../api.ts";
import SignIn from "../components/SignIn.vue";
import { LONG_PASSWORD } from "../contract.ts";

const props = defineProps<{ secret: string | null }>();
const emit = defineEmits<{ done: [name: string] }>();
const invited = ref("");
const password = ref("");
const again = ref("");
const error = ref("");
const busy = ref(false);

onMounted(async () => {
    document.title = props.secret ? "Welcome · Music Maker" : "Sign in · Music Maker";
    if (props.secret) {
        try {
            invited.value = (await api.invited(props.secret)).name;
        } catch (e) {
            error.value = (e as Error).message;
        }
    }
});

async function accept() {
    error.value = password.value === again.value ? "" : "The two passwords are not the same.";
    if (error.value) {
        return;
    }
    busy.value = true;
    try {
        emit("done", (await api.accept(props.secret!, password.value)).name);
    } catch (e) {
        error.value = (e as Error).message;
    }
    busy.value = false;
}

/** A phrase in E minor on six strings: fret, string from the top, place in sixteenths. */
const PHRASE = [
    [0, 5, 0], [2, 4, 2], [2, 3, 4], [0, 2, 6], [3, 1, 8], [0, 0, 10], [3, 1, 12], [0, 2, 14],
    [3, 5, 17], [2, 4, 19], [0, 3, 21], [0, 2, 23], [3, 1, 25], [3, 0, 27], [3, 1, 29], [0, 2, 31],
];
</script>

<template>
    <main>
        <section class="picture" aria-hidden="true">
            <svg viewBox="0 36 680 220" preserveAspectRatio="xMinYMid meet">
                <path v-for="n in 6" :key="n" :d="`M0 ${20 + 36 * n}H680`" />
                <path v-for="x in [336, 660]" :key="x" class="bar" :d="`M${x} 56V236`" />
                <g v-for="[fret, string, at] in PHRASE" :key="at">
                    <circle :cx="22 + 20 * at" :cy="56 + 36 * string" r="13" />
                    <text :x="22 + 20 * at" :y="63 + 36 * string">{{ fret }}</text>
                </g>
            </svg>
        </section>
        <section class="words">
            <h1>Music Maker</h1>
            <template v-if="!secret">
                <p>Turns a recording into a Guitar Pro tab you can check and correct.</p>
                <SignIn @done="emit('done', $event)" />
                <p class="small soft">Only invited people have an account. If you forgot your password, the admin can send you a new link.</p>
            </template>
            <template v-else-if="invited">
                <p>
                    Welcome. Your name here is <strong>{{ invited }}</strong>. Choose a password of {{ LONG_PASSWORD }} characters or more; a few
                    words you remember are better than one odd word.
                </p>
                <form class="entry" @submit.prevent="accept">
                    <!-- For the password managers. -->
                    <input class="hidden" name="username" autocomplete="username" :value="invited" readonly tabindex="-1" aria-hidden="true" />
                    <label class="stack">
                        <span>Password</span>
                        <input v-model="password" class="field" type="password" autocomplete="new-password" :minlength="LONG_PASSWORD" required />
                    </label>
                    <label class="stack">
                        <span>The same again</span>
                        <input v-model="again" class="field" type="password" autocomplete="new-password" required />
                    </label>
                    <p v-if="error" role="alert" class="wrong small">{{ error }}</p>
                    <button class="button primary" :disabled="busy">{{ busy ? "One moment…" : "Enter the studio" }}</button>
                </form>
            </template>
            <template v-else>
                <p v-if="error" role="alert" class="wrong">{{ error }}</p>
                <p v-if="error"><a href="#/">I already have a password</a></p>
            </template>
        </section>
    </main>
</template>

<style scoped>
main {
    min-height: 100vh;
    display: grid;
    grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
    padding: 0;
    gap: 0;
}
.picture {
    background: var(--card);
    border-right: 1px solid var(--line);
    overflow: hidden;
    display: flex;
    align-items: center;
}
/* As tall as asked, and cut at the right where the page ends. */
svg {
    height: min(100%, 340px);
    flex: none;
}
path {
    stroke: #3b4552;
    fill: none;
}
.bar {
    stroke: var(--soft);
    stroke-width: 2;
}
circle {
    fill: var(--card);
}
text {
    font: 500 19px var(--mono);
    fill: var(--bright);
    text-anchor: middle;
}
.words {
    align-self: center;
    display: flex;
    flex-direction: column;
    gap: 22px;
    padding: 40px clamp(20px, 6vw, 88px);
}
h1 {
    font-size: 36px;
    line-height: 1.1;
}
@media (max-width: 760px) {
    main {
        grid-template-columns: minmax(0, 1fr);
        grid-template-rows: 200px auto;
        align-content: start;
    }
    .picture {
        border-right: 0;
        border-bottom: 1px solid var(--line);
    }
    .words {
        align-self: start;
    }
}
</style>
