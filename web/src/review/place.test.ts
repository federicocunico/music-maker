import * as alphaTab from "@coderline/alphatab";
import { describe, expect, test } from "vitest";
import { beatTicks, checkBarFill, normalizeScore } from "../editor/normalize.ts";
import { type Bar, beatsOf, findNote, pitchOf, type Score, staffOf } from "./notes.ts";
import { fingering, moveNotes, placeNotes, positions, removeNote } from "./place.ts";

const GUITAR = 0;
const VOICE = 1;

/** Two bars of guitar (E2 = lowest string) and an empty voice part. */
function song(guitar: string, voice = "r.1 | r.1"): { score: Score; edit: <T>(fn: (touched: Set<Bar>) => T) => T } {
    const settings = new alphaTab.Settings();
    const tex = `\\track "Guitar" \\staff {tabs} ${guitar}\n\\track "Voice" \\staff {score} \\instrument flute ${voice}`;
    const score = alphaTab.importer.ScoreLoader.loadAlphaTex(tex, settings);
    return {
        score,
        edit(fn) {
            const touched = new Set<Bar>();
            const result = fn(touched);
            normalizeScore(score, settings, touched);
            for (const track of score.tracks) {
                for (const bar of track.staves[0].bars) {
                    expect(checkBarFill(bar)).toBe("ok");
                }
            }
            return result;
        },
    };
}

/** "start+length:pitches", with "~" for tied notes and "-" for rests. */
function read(score: Score, track: number, bar: number): string {
    return beatsOf(staffOf(score, track).bars[bar])
        .map((b) => {
            const notes = b.notes.map((n) => (n.isTieDestination ? "~" : "") + pitchOf(n)).sort();
            return `${b.playbackStart}+${beatTicks(b)}:${notes.join(",") || "-"}`;
        })
        .join(" ");
}

describe("placing a note", () => {
    test("in an empty bar, the rest around it stays complete", () => {
        const { score, edit } = song("r.1 | r.1");
        edit((t) => placeNotes(score, GUITAR, 0, [{ tick: 1200, length: 500, pitch: 52 }], t));
        expect(read(score, GUITAR, 0)).toBe("0+960:- 960+240:- 1200+480:52 1680+240:- 1920+1920:-");
        expect(findNote(score, GUITAR, 0, 1200, 52)).not.toBe(null);
    });

    test("inside a longer note, which then ends there", () => {
        const { score, edit } = song("3.6.1{} | r.1".replace("{}", ""));
        edit((t) => placeNotes(score, GUITAR, 0, [{ tick: 960, length: 5000, pitch: 50 }], t));
        expect(read(score, GUITAR, 0)).toBe("0+960:43 960+2880:50");
    });

    test("notes tied to the one that ends are removed", () => {
        const { score, edit } = song("3.6.1 | -.6.2 5.6.2");
        edit((t) => placeNotes(score, GUITAR, 0, [{ tick: 1920, length: 960, pitch: 50 }], t));
        expect(read(score, GUITAR, 0)).toBe("0+1920:43 1920+960:50 2880+960:-");
        expect(read(score, GUITAR, 1)).toBe("0+1920:- 1920+1920:45");
    });

    test("joins a chord on a free string within reach", () => {
        const { score, edit } = song(":4 3.6 3.6 3.6 3.6 | r.1");
        edit((t) => placeNotes(score, GUITAR, 0, [{ tick: 960, length: 960, pitch: 50 }], t));
        const beat = beatsOf(staffOf(score, GUITAR).bars[0])[1];
        expect(beat.notes.map((n) => [n.string, n.fret])).toEqual([
            [1, 3],
            [3, 0],
        ]);
    });

    test("a chord is fingered again when the new note needs its string", () => {
        // B2 on the lowest string blocks F2, which exists only there.
        const { score, edit } = song(":4 7.6 3.6 3.6 3.6 | r.1");
        edit((t) => placeNotes(score, GUITAR, 0, [{ tick: 0, length: 960, pitch: 41 }], t));
        const notes = beatsOf(staffOf(score, GUITAR).bars[0])[0].notes.map((n) => [n.string, n.fret]).sort();
        expect(notes).toEqual([
            [1, 1],
            [2, 2],
        ]);
    });

    test("notes no hand can play are refused and nothing changes", () => {
        const { score } = song(":4 3.6 3.6 3.6 3.6 | r.1");
        const before = read(score, GUITAR, 0);
        for (const pitch of [41, 20, 100]) {
            expect(() => placeNotes(score, GUITAR, 0, [{ tick: 0, length: 960, pitch }], new Set())).toThrow();
        }
        expect(read(score, GUITAR, 0)).toBe(before);
    });

    test("in a beat of triplets, it lands on the nearest one", () => {
        const { score, edit } = song(":8 3.6{tu 3} r{tu 3} 3.6{tu 3} :4 3.6 3.6 3.6 | r.1");
        edit((t) => placeNotes(score, GUITAR, 0, [{ tick: 240, length: 240, pitch: 50 }], t));
        expect(read(score, GUITAR, 0)).toBe("0+320:43 320+320:50 640+320:43 960+960:43 1920+960:43 2880+960:43");
    });

    test("every sixteenth of a bar can take a note of any length", () => {
        for (let tick = 0; tick < 3840; tick += 240) {
            for (const length of [60, 240, 480, 700, 960, 2000, 4000]) {
                for (const start of ["3.6.1", "r.1", ":8 3.6 3.6 3.6 3.6 3.6 3.6 3.6 3.6", "3.6.2{d} 3.6.4"]) {
                    const { score, edit } = song(`${start} | r.1`);
                    edit((t) => placeNotes(score, GUITAR, 0, [{ tick, length, pitch: 50 }], t));
                    expect(findNote(score, GUITAR, 0, tick, 50), `${start} at ${tick} for ${length}`).not.toBe(null);
                }
            }
        }
    });
});

describe("removing a note", () => {
    test("grace notes and sevens take no place of others, so nothing is filled up", () => {
        const { score, edit } = song(":16 5.6{gr} :4 3.6 :16 3.6{tu 7} 3.6{tu 7} 3.6{tu 7} 3.6{tu 7} 3.6{tu 7} 3.6{tu 7} 3.6{tu 7} :2 3.6 | r.1");
        const beats = beatsOf(staffOf(score, GUITAR).bars[0]);
        const count = beats.length;
        edit((t) => removeNote(beats[1].notes[0], t));
        expect(beatsOf(staffOf(score, GUITAR).bars[0])).toHaveLength(count);
    });

    test("an empty bar has rests as long as it is", () => {
        const { score, edit } = song("\\ts 9 8 3.6.4 r.4 r.4 r.4 r.8 | \\ts 3 4 r.2{d}", "\\ts 9 8 r.1 r.8 | \\ts 3 4 r.2{d}");
        edit((t) => removeNote(findNote(score, GUITAR, 0, 0, 43)!, t));
        expect(read(score, GUITAR, 0)).toBe("0+3840:- 3840+480:-");
        expect(read(score, GUITAR, 1)).toBe("0+2880:-");
    });

    test("what prolongs it goes too, and an empty bar has one rest", () => {
        const { score, edit } = song("r.2 3.6.2 | -.6.4 5.6.4 5.6.2");
        edit((t) => removeNote(findNote(score, GUITAR, 0, 1920, 43)!, t));
        expect(read(score, GUITAR, 0)).toBe("0+3840:-");
        expect(read(score, GUITAR, 1)).toBe("0+960:- 960+960:45 1920+1920:45");
    });
});

describe("moving notes to another part", () => {
    const all = (score: Score, ...bars: number[]) => bars.flatMap((b) => beatsOf(staffOf(score, GUITAR).bars[b]).flatMap((x) => x.notes));

    test("an empty part gets the same pitches, lengths and ties", () => {
        const { score, edit } = song(":4 (3.6 5.5) r 3.6.8 5.6.8 7.6.4 | -.6.2 3.5.2");
        const before = [read(score, GUITAR, 0), read(score, GUITAR, 1)];
        const result = edit((t) => moveNotes(score, all(score, 0, 1), VOICE, t));
        expect(result.left).toBe(0);
        expect(read(score, VOICE, 0)).toBe(before[0]);
        expect(read(score, GUITAR, 0)).toBe("0+3840:-");
        expect(read(score, GUITAR, 1)).toBe("0+3840:-");
        // A sound tied over the bar line ends at it.
        expect(read(score, VOICE, 1)).toBe("0+1920:- 1920+1920:48");
        expect(before[1]).toBe("0+1920:~47 1920+1920:48");
    });

    test("notes that were there stay, and the place of the new ones is exact", () => {
        const { score, edit } = song(":8 r 3.6 r 5.6 r 7.6 r 8.6 | r.1", "C4.1 | r.1");
        edit((t) => moveNotes(score, all(score, 0), VOICE, t));
        const starts = [480, 1440, 2400, 3360];
        expect(starts.map((tick, i) => !!findNote(score, VOICE, 0, tick, [43, 45, 47, 48][i]))).toEqual([true, true, true, true]);
        expect(findNote(score, VOICE, 0, 0, 60)).not.toBe(null);
    });

    test("only what the other instrument can play moves", () => {
        const { score, edit } = song("r.1 | r.1", ":2 C4 C1 | r.1");
        const notes = beatsOf(staffOf(score, VOICE).bars[0]).flatMap((b) => b.notes);
        const result = edit((t) => moveNotes(score, notes, GUITAR, t));
        expect(result).toMatchObject({ left: 1 });
        expect(findNote(score, GUITAR, 0, 0, 60)).not.toBe(null);
        expect(read(score, VOICE, 0)).toBe("0+1920:- 1920+1920:24");
    });
});

describe("strings", () => {
    const staff = () => staffOf(song("r.1 | r.1").score, GUITAR);

    test("positions are real and fingerings fit a hand", () => {
        expect(positions(staff(), 45)).toEqual([
            { string: 2, fret: 0 },
            { string: 1, fret: 5 },
        ]);
        expect(positions(staff(), 30)).toEqual([]);
        const chord = fingering(staff(), [43, 47, 50, 55, 59, 67], 3)!;
        expect(chord.map((c) => c.fret)).toEqual([3, 2, 0, 0, 0, 3]);
        expect(fingering(staff(), [40, 41], 3)).toBe(null);
    });

    test("frets are counted from the capo", () => {
        const { score, edit } = song("\\capo 3 r.1 | r.1");
        expect(positions(staffOf(score, GUITAR), 48)).toEqual([
            { string: 2, fret: 0 },
            { string: 1, fret: 5 },
        ]);
        edit((t) => placeNotes(score, GUITAR, 0, [{ tick: 0, length: 3840, pitch: 44 }], t));
        const [note] = beatsOf(staffOf(score, GUITAR).bars[0])[0].notes;
        expect([note.string, note.fret, pitchOf(note)]).toEqual([1, 1, 44]);
    });
});
