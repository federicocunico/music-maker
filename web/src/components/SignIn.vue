<script setup lang="ts">
/** Name and password. Used by the first page, and over a page whose session has ended. */
import { ref } from "vue";
import { api } from "../api.ts";

const props = defineProps<{ name?: string }>();
const emit = defineEmits<{ done: [name: string] }>();
const name = ref(props.name ?? "");
const password = ref("");
const error = ref("");
const busy = ref(false);

async function enter() {
    busy.value = true;
    error.value = "";
    try {
        emit("done", (await api.signIn(name.value, password.value)).name);
    } catch (e) {
        error.value = (e as Error).message;
        password.value = "";
    }
    busy.value = false;
}
</script>

<template>
    <form class="entry" @submit.prevent="enter">
        <label class="stack">
            <span>Name</span>
            <input v-model="name" class="field" name="username" autocomplete="username" autocapitalize="none" spellcheck="false" required />
        </label>
        <label class="stack">
            <span>Password</span>
            <input v-model="password" class="field" type="password" name="password" autocomplete="current-password" required />
        </label>
        <p v-if="error" role="alert" class="wrong small">{{ error }}</p>
        <button class="button primary" :disabled="busy">{{ busy ? "Signing in…" : "Sign in" }}</button>
    </form>
</template>
