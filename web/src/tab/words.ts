/** How notes and places are said on the screen. */
import { beatName, type Note } from "../review/notes.ts";

const STRING_NAMES = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"];

/** "Low E string" or "high E string" when a guitar has two. */
export function stringName(tuning: number[], string: number): string {
    const pitch = tuning[tuning.length - string];
    const name = STRING_NAMES[pitch % 12];
    const same = tuning.filter((t) => t % 12 === pitch % 12);
    const which = same.length < 2 ? "" : pitch === Math.min(...same) ? "low " : pitch === Math.max(...same) ? "high " : "middle ";
    return `${which}${name} string`;
}

export function placeText(bar: number, tick: number, denominator: number, note?: Note | null): string {
    const tuning = note?.beat.voice.bar.staff.tuning ?? [];
    const where = note && tuning.length ? `, ${stringName(tuning, note.string)}, fret ${note.fret}` : "";
    return `Bar ${bar + 1}, beat ${beatName(tick, denominator)}${where}`;
}

const WORDS: Record<string, string> = {
    clean_electric_guitar: "clean guitar",
    distorted_electric_guitar: "distorted guitar",
    acoustic_piano: "piano",
    electric_bass: "bass",
};

/** "Heard in 3 of 4 passes: twice as clean guitar, once as piano." */
export function heardText(heard: string[], passes: number): string {
    const tally = new Map<string, number>();
    for (const id of heard) {
        const name = WORDS[id] ?? id.replaceAll("_", " ");
        tally.set(name, (tally.get(name) ?? 0) + 1);
    }
    const names = [...tally].sort((a, b) => b[1] - a[1]);
    const times = (n: number) => (n === 1 ? "once" : n === 2 ? "twice" : `${n} times`);
    const how = names.length === 1 ? `as ${names[0][0]}` : names.map(([name, n]) => `${times(n)} as ${name}`).join(", ");
    return `Heard in ${heard.length} of ${passes} passes${names.length ? `: ${how}` : ""}.`;
}
