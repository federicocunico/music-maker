<script setup lang="ts">
/** The head of every page that is not about one song: where one is, who one is, and the way out. */
import { api } from "../api.ts";
import { go, route } from "../common.ts";
import { me } from "../who.ts";

const PAGES = [
    { page: "songs", href: "#/", name: "Songs", shown: () => true },
    { page: "admin", href: "#/admin", name: "Admin", shown: () => me.value.admin },
    { page: "account", href: "#/account", name: "Account", shown: () => me.value.remote },
];

async function signOut() {
    await api.signOut().catch(() => {}); // the session may be over already
    go("#/");
    location.reload(); // nothing of this person stays in the page
}
</script>

<template>
    <header>
        <h1>Music Maker</h1>
        <span v-if="!me.server" class="soft small">Running on this computer only</span>
        <template v-else>
            <nav aria-label="Pages" class="small">
                <component
                    :is="p.page === route.page ? 'span' : 'a'"
                    v-for="p in PAGES.filter((p) => p.shown())"
                    :key="p.page"
                    :href="p.page === route.page ? undefined : p.href"
                    :aria-current="p.page === route.page ? 'page' : undefined"
                    >{{ p.name }}</component
                >
            </nav>
            <div class="who small">
                <span class="soft">{{ me.remote ? `Signed in as ${me.name}` : "On the server's computer" }}</span>
                <button v-if="me.remote" type="button" class="button quiet" @click="signOut">Sign out</button>
            </div>
        </template>
    </header>
</template>

<style scoped>
header {
    padding: 14px 28px;
    min-height: 69px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 28px;
    border-bottom: 1px solid var(--line);
}
nav {
    display: flex;
    gap: 4px;
}
nav > * {
    display: inline-flex;
    align-items: center;
    min-height: 40px;
    padding: 0 12px;
    border-radius: 6px;
    text-decoration: none;
}
nav [aria-current] {
    background: var(--selected);
    color: #fff;
    font-weight: 600;
}
.who {
    margin-left: auto;
    display: flex;
    align-items: center;
    gap: 4px;
}
</style>
