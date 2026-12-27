/**
 * Snapshot-based undo/redo. Each checkpoint stores the full score serialized
 * through alphaTab's JsonConverter — restoring re-runs the importer pipeline,
 * so every derived link (ties, chains, lookups) is recomputed correctly.
 * Inverse commands were rejected by design: finish() side effects are too
 * entangled to undo reliably (see docs/superpowers/specs/2026-07-05-gp-editor-design.md).
 *
 * Studio change: a snapshot can carry data that lives beside the score, and
 * steps that leave the score as it is share one snapshot of it.
 */
import * as alphaTab from "@coderline/alphatab";

type Score = alphaTab.model.Score;
type Settings = alphaTab.Settings;

const { JsonConverter } = alphaTab.model;

/** Data that is undone together with the score. */
export interface SideData {
    save(): unknown;
    restore(data: unknown): void;
}

interface Snapshot {
    score: string;
    side: unknown;
}

export class SnapshotHistory {
    private undoStack: Snapshot[] = [];
    private redoStack: Snapshot[] = [];
    /** The current score, when it is known to be equal to a snapshot. */
    private known: string | null = null;

    constructor(private readonly limit: number = 50, private readonly side: SideData | null = null) {}

    private snapshot(score: Score): Snapshot {
        return { score: this.known ?? JsonConverter.scoreToJson(score), side: this.side?.save() };
    }

    get canUndo(): boolean {
        return this.undoStack.length > 0;
    }

    get canRedo(): boolean {
        return this.redoStack.length > 0;
    }

    /** Record the current state BEFORE a mutation runs. Clears the redo stack. */
    checkpoint(score: Score, scoreStays = false): void {
        const snapshot = this.snapshot(score);
        this.known = scoreStays ? snapshot.score : null;
        this.undoStack.push(snapshot);
        if (this.undoStack.length > this.limit) {
            this.undoStack.shift();
        }
        this.redoStack = [];
    }

    /** Drop the most recent checkpoint (used when a transaction fails validation). */
    discardCheckpoint(): void {
        const snapshot = this.undoStack.pop();
        this.known = null;
        if (snapshot) {
            this.side?.restore(snapshot.side);
        }
    }

    /** Studio change: go back to the most recent checkpoint, as if what came after it had never been. */
    takeBack(settings: Settings): Score {
        return this.bringBack(this.undoStack.pop()!, settings);
    }

    undo(current: Score, settings: Settings): Score | null {
        const snapshot = this.undoStack.pop();
        if (snapshot === undefined) {
            return null;
        }
        this.redoStack.push(this.snapshot(current));
        return this.bringBack(snapshot, settings);
    }

    redo(current: Score, settings: Settings): Score | null {
        const snapshot = this.redoStack.pop();
        if (snapshot === undefined) {
            return null;
        }
        this.undoStack.push(this.snapshot(current));
        return this.bringBack(snapshot, settings);
    }

    private bringBack(snapshot: Snapshot, settings: Settings): Score {
        this.known = snapshot.score;
        this.side?.restore(snapshot.side);
        return JsonConverter.jsonToScore(snapshot.score, settings);
    }

    clear(): void {
        this.undoStack = [];
        this.redoStack = [];
        this.known = null;
    }
}
