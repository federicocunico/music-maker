/** What can be said about the tracks of a sheet without asking the server. */
import type { Assumed, Kinds, SheetTrack, TracksQuestion, TracksValue } from "../api.ts";

type Proposal = TracksQuestion["proposal"];
type StaffKind = Proposal["staves"][number]["kind"];

/** Seen on white paper and on the dark page. Names stand beside them, so nothing is said by colour alone. */
const COLORS = ["#f08a5d", "#5aa2e6", "#3fb598", "#a58bea", "#d9a93c", "#ec7fa9", "#7fbf5f", "#4fb8cc", "#c98a5a", "#8f9db0"];

/** The colour goes with the first staff of a track, so it stays when other tracks are joined, split or left out. */
export function colorOfTrack(proposal: Proposal, track: SheetTrack): string {
    const first = proposal.value.tracks.map((t) => t.staves[0]);
    const order = [...first, ...proposal.staves.map((s) => s.id).filter((id) => !first.includes(id))];
    return COLORS[Math.max(0, order.indexOf(track.staves[0])) % COLORS.length];
}

const kindsOf = (proposal: Proposal, staves: string[]): StaffKind[] => staves.flatMap((id) => proposal.staves.find((s) => s.id === id)?.kind ?? []);

export const isDrums = (proposal: Proposal, track: SheetTrack): boolean => kindsOf(proposal, track.staves).includes("drums");
/** How many strings its tab has; null for a track without one. */
export const stringsOnPaper = (proposal: Proposal, track: SheetTrack): number | null =>
    proposal.staves.find((s) => s.kind === "tab" && track.staves.includes(s.id))?.strings ?? null;

/** What a track is made of on the paper. */
export function stavesInWords(proposal: Proposal, track: SheetTrack): string {
    const kinds = kindsOf(proposal, track.staves);
    const [notes, tabs] = [kinds.filter((k) => k !== "tab").length, kinds.length - kinds.filter((k) => k !== "tab").length];
    const staff = kinds.includes("drums") ? "drum staff" : "staff";
    const words = [notes === 1 ? staff : notes > 1 ? `two ${staff.replace("staff", "staves")}` : "", tabs ? "tab" : ""].filter(Boolean).join(" and ");
    return words[0].toUpperCase() + words.slice(1);
}

/** The tracks that can be one with this: at most two staves of notes and one tab, and drums only with drums. */
export function partners(proposal: Proposal, value: TracksValue, track: SheetTrack): SheetTrack[] {
    return value.tracks.filter((other) => {
        const kinds = kindsOf(proposal, [...track.staves, ...other.staves]);
        const tabs = kinds.filter((k) => k === "tab").length;
        const drums = kinds.filter((k) => k === "drums").length;
        return other !== track && tabs < 2 && kinds.length - tabs < 3 && (!drums || drums === kinds.length);
    });
}

/** The staves in no track, as the tracks they would be. */
export function leftOut(proposal: Proposal, value: TracksValue, tunings: Kinds["tunings"]): SheetTrack[] {
    const used = new Set(value.tracks.flatMap((t) => t.staves));
    const ids = new Set([...value.tracks, ...proposal.value.tracks].map((t) => t.id));
    const proposed = new Set(proposal.value.tracks.flatMap((t) => t.staves));
    const free = () => {
        let n = 1;
        while (ids.has(`t${n}`)) {
            n++;
        }
        ids.add(`t${n}`);
        return `t${n}`;
    };
    const parts = proposal.value.tracks
        .map((t) => ({ ...t, staves: t.staves.filter((s) => !used.has(s)) }))
        .filter((t) => t.staves.length)
        .map((t) => (value.tracks.some((other) => other.id === t.id) ? { ...t, id: free() } : t));
    const alone = proposal.staves
        .filter((s) => !used.has(s.id) && !proposed.has(s.id))
        .map((s) => {
            const kind = s.kind === "drums" ? "drums" : s.strings && s.strings < 6 ? "bass" : "guitar";
            const strings = tunings.filter((t) => t.kind === kind).sort((a, b) => Number(b.strings.length === s.strings) - Number(a.strings.length === s.strings))[0]?.strings ?? null;
            return { id: free(), name: `Staff ${proposal.staves.indexOf(s) + 1}`, kind, staves: [s.id], strings, capo: 0 };
        });
    return [...parts, ...alone];
}

/** The answer with a track more, in the place its staves have on the paper. */
export function broughtBack(proposal: Proposal, value: TracksValue, track: SheetTrack): TracksValue {
    const at = (t: SheetTrack) => proposal.staves.findIndex((s) => s.id === t.staves[0]);
    return { ...value, tracks: [...value.tracks, track].sort((a, b) => at(a) - at(b)) };
}

/** What was taken for something not printed, while the answer still has it. As ``still_assumed`` of the server. */
export function stillAssumed(item: Assumed, value: TracksValue, proposed: TracksValue): boolean {
    const field = item.what === "tuning" ? "strings" : item.what;
    const [now, before] = [value, proposed].map((v) => (item.track === null ? v : v.tracks.find((t) => t.id === item.track)) as Record<string, unknown> | undefined);
    return !!now && (!before || JSON.stringify(now[field]) === JSON.stringify(before[field]));
}

const LETTERS: Record<string, number> = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };

/** Open strings from their names, the lowest first: "D A D G A D". Names have no octave, so each
 * string takes the pitch closest to the one it has in ``near``. */
export function readTuning(text: string, near: number[]): number[] | null {
    const words = text.trim().split(/[\s,]+/);
    const names = words.length > 1 ? words : (words[0].match(/[A-G][#♯b♭]?/g) ?? []);
    if (names.length !== near.length || (words.length === 1 && names.join("") !== words[0]) || !names.every((n) => /^[A-Ga-g][#♯b♭]?$/.test(n))) {
        return null;
    }
    return names.map((name, i) => {
        const pitch = LETTERS[name[0].toUpperCase()] + (/[#♯]/.test(name) ? 1 : /.[b♭]/.test(name) ? -1 : 0);
        return pitch + 12 * Math.round((near[i] - pitch) / 12);
    });
}
