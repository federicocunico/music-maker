import { onUnmounted, ref } from "vue";
import type { Player } from "./player.ts";

/** Recordings to hear: a list at full volume, or each with its volume from 0 to 1. */
export type Sounds = string[] | Record<string, number>;

const volumes = (sounds: Sounds) => (Array.isArray(sounds) ? Object.fromEntries(sounds.map((s) => [s, 1])) : sounds);

/** Buttons that play one sound at a time, optionally from a place in the song. */
export function useSolo(player: Player) {
    const current = ref<string | null>(null);

    function playing(id: string): boolean {
        return current.value === id && player.state.playing;
    }

    function toggle(id: string, sounds: Sounds, start?: number, end?: number): void {
        if (playing(id)) {
            player.pause();
            return;
        }
        const switched = current.value !== id;
        current.value = id;
        player.mix(volumes(sounds));
        if (start !== undefined) {
            const { position } = player.state;
            player.setLoop(end === undefined ? null : { start, end });
            // Switching between two stems of one place keeps the position, to compare them.
            if (position < start || (end === undefined ? switched : position >= end)) {
                player.seek(start);
            }
        }
        void player.play();
    }

    /** Play from a chosen moment, repeating from `start` to `end` when given. */
    function playFrom(id: string, sounds: Sounds, at: number, start?: number, end?: number): void {
        current.value = id;
        player.mix(volumes(sounds));
        player.setLoop(start === undefined || end === undefined ? null : { start, end });
        player.seek(at);
        void player.play();
    }

    /** New volumes for what is playing now. */
    function remix(sounds: Sounds): void {
        player.mix(volumes(sounds));
    }

    onUnmounted(() => player.pause());
    return { current, playing, toggle, playFrom, remix };
}
