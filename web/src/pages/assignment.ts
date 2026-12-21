/** Answers to "who plays these notes", kept as the operations the pipeline applies. */
import type { Operation } from "../api.ts";

interface Range {
    start: number;
    end: number;
}
const EDGE = 0.002;

const about = (o: Operation, pair: [string, string]) =>
    o.op === "reassign" && !!o.doubtful && pair.includes(o.part) && pair.includes(o.to!);

/** Give the doubtful notes of a range to one part, or back to the suggestion with null. */
export function assign(operations: Operation[], pair: [string, string], range: Range, owner: string | null): Operation[] {
    const kept = operations.flatMap((o) => {
        if (!about(o, pair) || o.end! <= range.start + EDGE || o.start! >= range.end - EDGE) {
            return [o];
        }
        // An answer for more bars stays in force outside this range.
        const sides = [
            { ...o, end: range.start },
            { ...o, start: range.end },
        ];
        return sides.filter((s) => s.end! - s.start! > EDGE);
    });
    if (!owner) {
        return kept;
    }
    const other = pair.find((p) => p !== owner)!;
    return [...kept, { op: "reassign", part: other, to: owner, ...range, doubtful: true }];
}

/** The part a whole range was given to, or null when the suggestion is in force. */
export function ownerIn(operations: Operation[], pair: [string, string], range: Range): string | null {
    const found = operations.find((o) => about(o, pair) && o.start! <= range.start + EDGE && o.end! >= range.end - EDGE);
    return found?.to ?? null;
}
