import { inject, type InjectionKey, type ShallowRef } from "vue";
import type { Player } from "./player.ts";

export const playerKey: InjectionKey<ShallowRef<Player | null>> = Symbol("player");

/** The player of the open song. Screens are shown only after it exists. */
export function usePlayer(): Player {
    return inject(playerKey)!.value!;
}
