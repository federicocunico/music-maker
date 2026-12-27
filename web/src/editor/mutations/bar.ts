/**
 * Bar-level (structural) mutations. These operate on ALL tracks so that
 * score.masterBars and every staff's bars stay in sync. They do raw splices;
 * callers MUST run rebuildScore() afterwards (Tier-2 normalization) to
 * recompute masterbar linking, indices and start ticks.
 */
import * as alphaTab from "@coderline/alphatab";
import { restsFor } from "../normalize.ts";
import { EditorValidationError } from "../validation.ts";

type Score = alphaTab.model.Score;
type MasterBar = alphaTab.model.MasterBar;

/** Create a rest-only bar in every staff at masterbar position `index` (before the current occupant). */
export function insertBar(score: Score, index: number): void {
    if (index < 0 || index > score.masterBars.length) {
        throw new EditorValidationError(`Invalid bar index ${index}`);
    }

    const reference = score.masterBars[Math.max(0, Math.min(index - 1, score.masterBars.length - 1))];

    const masterBar = new alphaTab.model.MasterBar();
    masterBar.timeSignatureNumerator = reference.timeSignatureNumerator;
    masterBar.timeSignatureDenominator = reference.timeSignatureDenominator;
    masterBar.timeSignatureCommon = reference.timeSignatureCommon;
    masterBar.tripletFeel = reference.tripletFeel;

    // Inserting before bar 0: the song-start tempo automation lives on the old
    // first bar. It must move to the new first bar, or export falls back to the
    // default tempo and the song starts at the wrong speed.
    if (index === 0) {
        const startTempo = reference.tempoAutomations.findIndex((a) => a.ratioPosition === 0);
        if (startTempo >= 0) {
            masterBar.tempoAutomations.push(reference.tempoAutomations[startTempo]);
            reference.tempoAutomations.splice(startTempo, 1);
        }
    }

    score.masterBars.splice(index, 0, masterBar);
    masterBar.score = score;

    for (const track of score.tracks) {
        for (const staff of track.staves) {
            const refBar = staff.bars[Math.max(0, Math.min(index - 1, staff.bars.length - 1))];

            const bar = new alphaTab.model.Bar();
            bar.clef = refBar.clef;
            bar.clefOttava = refBar.clefOttava;
            bar.keySignature = refBar.keySignature;
            bar.keySignatureType = refBar.keySignatureType;

            // Mirror the reference bar's voice layout: voice 0 becomes a real
            // rest voice, as long as the bar (Studio change), extra GP voice
            // slots stay placeholder-empty.
            for (let v = 0; v < refBar.voices.length; v++) {
                const voice = new alphaTab.model.Voice();
                const beats = v ? [new alphaTab.model.Beat()] : restsFor(masterBar.calculateDuration());
                for (const beat of beats) {
                    beat.isEmpty = v > 0;
                    voice.addBeat(beat);
                }
                bar.addVoice(voice);
            }

            staff.bars.splice(index, 0, bar);
            bar.staff = staff;
        }
    }
}

/** Append a rest-only bar at the end of the score. */
export function appendBar(score: Score): void {
    insertBar(score, score.masterBars.length);
}

const { Direction } = alphaTab.model;

/** Where a jump goes to. These stand at the start of a bar; the jumps, and the end of the song, at its end. */
const TARGETS: ReadonlySet<alphaTab.model.Direction> = new Set([Direction.TargetSegno, Direction.TargetSegnoSegno, Direction.TargetCoda, Direction.TargetDoubleCoda]);

/** What is written at the start of a bar that goes, for the one after it. */
function giveToNext(removed: MasterBar, next: MasterBar): void {
    // The tempo there is the last one before it, unless it has its own.
    const tempo = removed.tempoAutomations.at(-1);
    if (tempo && !next.tempoAutomations.some((a) => a.ratioPosition === 0)) {
        next.tempoAutomations.unshift(Object.assign(new alphaTab.model.Automation(), tempo, { ratioPosition: 0 }));
    }
    next.section ??= removed.section;
    removed.directions?.forEach((d) => TARGETS.has(d) && next.addDirection(d));
    if (removed.isRepeatStart && !removed.isRepeatEnd) {
        next.isRepeatStart = true;
    }
}

/**
 * The end of a repeat and its endings, without the bar at `index`. An ending of
 * several bars loses one of them. One of a single bar goes, and those after it count
 * from there; when none is left before the end of the repeat, all of it is repeated.
 */
function closeRepeat(bars: MasterBar[], index: number): void {
    const removed = bars[index];
    if (removed.isRepeatStart && removed.isRepeatEnd) {
        return; // it was the whole repeat
    }
    const opening = bars.slice(0, index + 1).findLastIndex((b) => b.isRepeatStart);
    const following = bars.findIndex((b, i) => i > index && b.isRepeatStart);
    const before = bars.slice(Math.max(opening, 0), index);
    const after = bars.slice(index + 1, following < 0 ? bars.length : following);
    const previous = before.at(-1);
    const next = after.at(0);

    // Some programs name an ending in its first bar only.
    const end = after.findIndex((b) => b.isRepeatEnd || b.alternateEndings);
    if (removed.alternateEndings && !removed.isRepeatEnd && next && !next.alternateEndings && after[end]?.isRepeatEnd && !after[end].alternateEndings) {
        next.alternateEndings = removed.alternateEndings;
    }
    const rest = [...before, ...after];
    const gone = removed.alternateEndings & ~rest.reduce((all, b) => all | b.alternateEndings, 0);
    const shift = (endings: number) => {
        let result = 0;
        for (let bit = 0, to = 0; bit < alphaTab.model.MasterBar.MaxAlternateEndings; bit++) {
            if (!(gone & (1 << bit))) {
                result |= endings & (1 << bit) ? 1 << to : 0;
                to++;
            }
        }
        return result;
    };
    const later = gone ? rest.filter((b) => shift(b.alternateEndings) !== b.alternateEndings) : [];
    later.forEach((b) => (b.alternateEndings = shift(b.alternateEndings)));

    if (removed.isRepeatEnd && !rest.some((b) => b.isRepeatEnd)) {
        if (previous) {
            previous.repeatCount = removed.repeatCount;
        }
        later.forEach((b) => (b.alternateEndings = 0));
    } else if (later.length) {
        const fewer = [...gone.toString(2)].filter((digit) => digit === "1").length;
        rest.filter((b) => b.isRepeatEnd).forEach((b) => (b.repeatCount = Math.max(2, b.repeatCount - fewer)));
    }
}

/**
 * Delete the bar at `index` from the masterbars and every staff. What is written in it
 * for the bars around, such as a tempo or one side of a repeat, goes to its neighbours.
 */
export function deleteBar(score: Score, index: number): void {
    if (score.masterBars.length <= 1) {
        throw new EditorValidationError("Cannot delete the only bar of the score");
    }
    if (index < 0 || index >= score.masterBars.length) {
        throw new EditorValidationError(`Invalid bar index ${index}`);
    }

    const removed = score.masterBars[index];
    const previous = index > 0 ? score.masterBars[index - 1] : null;
    closeRepeat(score.masterBars, index);
    if (index + 1 < score.masterBars.length) {
        giveToNext(removed, score.masterBars[index + 1]);
    }
    if (previous) {
        removed.directions?.forEach((d) => !TARGETS.has(d) && previous.addDirection(d));
        previous.isDoubleBar ||= removed.isDoubleBar;
    }

    score.masterBars.splice(index, 1);
    for (const track of score.tracks) {
        for (const staff of track.staves) {
            staff.bars.splice(index, 1);
        }
    }
}
