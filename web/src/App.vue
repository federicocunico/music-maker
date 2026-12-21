<script setup lang="ts">
import { route } from "./common.ts";
import SongPage from "./pages/SongPage.vue";
import SongsPage from "./pages/SongsPage.vue";
</script>

<template>
    <SongPage v-if="route.song" :key="route.song" :id="route.song" :step="route.step" />
    <SongsPage v-else />
</template>
