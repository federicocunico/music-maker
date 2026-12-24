<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../api.ts";
import TopBar from "../components/TopBar.vue";
import { LONG_PASSWORD } from "../contract.ts";
import { me } from "../who.ts";

const current = ref("");
const password = ref("");
const again = ref("");
const error = ref("");
const saved = ref(false);
const busy = ref(false);
onMounted(() => (document.title = "Account · Music Maker"));

async function change() {
    saved.value = false;
    error.value = password.value === again.value ? "" : "The two new passwords are not the same.";
    if (error.value) {
        return;
    }
    busy.value = true;
    try {
        await api.changePassword(current.value, password.value);
        saved.value = true;
        current.value = password.value = again.value = "";
    } catch (e) {
        error.value = (e as Error).message;
    }
    busy.value = false;
}

async function everywhere() {
    try {
        await api.signOutEverywhere();
        location.reload();
    } catch (e) {
        error.value = (e as Error).message;
    }
}
</script>

<template>
    <div class="page">
        <TopBar />
        <main>
            <section class="stack">
                <h2>Password</h2>
                <p v-if="me.admin">The admin's password is changed on the server's computer, with <code>make server-password</code>.</p>
                <form v-else class="entry" @submit.prevent="change">
                    <input class="hidden" name="username" autocomplete="username" :value="me.name" readonly tabindex="-1" aria-hidden="true" />
                    <label class="stack">
                        <span>The one you use now</span>
                        <input v-model="current" class="field" type="password" autocomplete="current-password" required />
                    </label>
                    <label class="stack">
                        <span>The new one, {{ LONG_PASSWORD }} characters or more</span>
                        <input v-model="password" class="field" type="password" autocomplete="new-password" :minlength="LONG_PASSWORD" required />
                    </label>
                    <label class="stack">
                        <span>The new one again</span>
                        <input v-model="again" class="field" type="password" autocomplete="new-password" required />
                    </label>
                    <p v-if="saved" role="status" class="small">Changed. Other browsers where you were signed in must sign in again.</p>
                    <button class="button primary" :disabled="busy">Change the password</button>
                </form>
            </section>
            <section class="stack">
                <h2>Signed in elsewhere</h2>
                <p>If you left your account open on another computer, this closes it there and here.</p>
                <div><button type="button" class="button" @click="everywhere">Sign out everywhere</button></div>
            </section>
            <p v-if="error" role="alert" class="wrong">{{ error }}</p>
        </main>
    </div>
</template>

<style scoped>
main {
    width: 100%;
    max-width: 1320px;
    margin: 0 auto;
    padding-top: 36px;
    gap: 44px;
}
</style>
