<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { api } from "./api.ts";
import { route } from "./common.ts";
import ModalDialog from "./components/ModalDialog.vue";
import SignIn from "./components/SignIn.vue";
import AccountPage from "./pages/AccountPage.vue";
import EntryPage from "./pages/EntryPage.vue";
import SongPage from "./pages/SongPage.vue";
import SongsPage from "./pages/SongsPage.vue";
import { me } from "./who.ts";

const AdminPage = defineAsyncComponent(() => import("./pages/AdminPage.vue"));

const known = ref(false);
const error = ref("");
/** Who was signed in when the page was opened. A session that ends later leaves the page as it is, with its unsaved work. */
const person = ref("");

async function ask() {
    try {
        me.value = await api.me();
        person.value = me.value.name ?? "";
        known.value = true;
    } catch (e) {
        error.value = (e as Error).message;
    }
}
onMounted(ask);

const inviting = computed(() => me.value.remote && route.value.page === "invite");

async function entered() {
    // The address may hold the invitation, which is used up.
    history.replaceState(null, "", location.pathname);
    known.value = false; // closes what is open, which could else ask to stay
    await nextTick();
    location.reload();
}

async function look() {
    if (person.value && me.value.remote && !document.hidden) {
        me.value = await api.me().catch(() => me.value);
    }
}
// Someone else signed in, here or in another tab: nothing of the first person may stay.
watch(
    () => me.value.name,
    (name) => person.value && name && name !== person.value && entered(),
);
onMounted(() => {
    window.addEventListener("focus", look);
    document.addEventListener("visibilitychange", look);
});
onUnmounted(() => {
    window.removeEventListener("focus", look);
    document.removeEventListener("visibilitychange", look);
});

watch(
    () => route.value.page,
    () => scrollTo(0, 0),
);
</script>

<template>
    <p v-if="error" role="alert" class="notice">{{ error }}</p>
    <template v-else-if="known">
        <EntryPage v-if="inviting || (me.remote && !person)" :key="route.secret ?? ''" :secret="route.secret" @done="entered" />
        <template v-else>
            <SongPage v-if="route.song" :key="route.song" :id="route.song" :step="route.step" />
            <AdminPage v-else-if="route.page === 'admin' && me.server" />
            <AccountPage v-else-if="route.page === 'account' && me.remote" />
            <SongsPage v-else />
            <ModalDialog v-if="me.remote && !me.name" title="Sign in again to go on" @close="() => {}">
                <p>Your session has ended. What you were doing is still here.</p>
                <SignIn :name="person" @done="look" />
            </ModalDialog>
        </template>
    </template>
</template>
