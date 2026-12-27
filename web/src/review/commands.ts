/** Every command of the score, for the keyboard and for the buttons. */
import type { Session } from "./session.ts";

export interface Outside {
    /** Playback, dialogs and files: what does not belong to the score. */
    [command: string]: () => void;
}

export function commands(session: Session, outside: Outside): (command: string, arg?: number) => void {
    const c = session.controller;
    const move = (go: () => void) => () => session.move(go);
    const here = (change: () => ReturnType<typeof c.undo>) => session.here(() => session.run(change));
    const edit = (change: () => ReturnType<typeof c.undo>) => () => here(change);
    const markHere = () => session.state.marks.find((m) => m.id === session.state.selected);

    const table: Record<string, (arg: number) => void> = {
        moveLeft: move(() => c.cursor.moveBeat(-1)),
        moveRight: move(() => c.cursor.moveBeat(1)),
        stringUp: move(() => c.cursor.moveString(1)),
        stringDown: move(() => c.cursor.moveString(-1)),
        prevBar: move(() => c.cursor.toBar(c.cursor.pos.barIndex - 1)),
        nextBar: move(() => c.cursor.toBar(c.cursor.pos.barIndex + 1)),
        barStart: move(() => c.cursor.toBarEdge("start")),
        barEnd: move(() => c.cursor.toBarEdge("end")),
        scoreStart: move(() => c.cursor.toScoreEdge("start")),
        scoreEnd: move(() => c.cursor.toScoreEdge("end")),

        nextDoubt: () => session.step(1),
        previousDoubt: () => session.step(-1),
        keepNote: () => {
            const mark = markHere();
            const doubt = session.state.doubts.find((d) => d.id === session.state.selected);
            if (mark) {
                session.accept(mark);
            } else if (doubt) {
                session.acceptDoubt(doubt);
            }
        },
        deleteNote: () => {
            const mark = markHere();
            if (mark) {
                session.reject(mark);
            } else {
                here(() => c.deleteNoteAtCursor());
            }
        },

        setFret: (fret) => here(() => c.setFretAtCursor(fret)),
        setDuration: (value) => here(() => c.setDurationAtCursor(value)),
        durationLonger: edit(() => c.stepDurationAtCursor(1)),
        durationShorter: edit(() => c.stepDurationAtCursor(-1)),
        toggleDot: edit(() => c.toggleDotAtCursor()),
        toggleRest: edit(() => c.toggleRestAtCursor()),
        toggleTie: edit(() => c.toggleTieAtCursor()),
        insertBeat: edit(() => c.insertBeatAtCursor()),
        deleteBeat: edit(() => c.deleteBeatAtCursor()),
        insertBar: () => session.insertBar(),
        appendBar: () => session.run(() => c.appendBarAtEnd()),
        deleteBar: () => session.deleteBar(),

        toggleHammer: edit(() => c.toggleNoteEffectAtCursor("hammerPull")),
        togglePalmMute: edit(() => c.toggleNoteEffectAtCursor("palmMute")),
        toggleLetRing: edit(() => c.toggleNoteEffectAtCursor("letRing")),
        toggleDead: edit(() => c.toggleNoteEffectAtCursor("dead")),
        toggleGhost: edit(() => c.toggleNoteEffectAtCursor("ghost")),
        toggleStaccato: edit(() => c.toggleNoteEffectAtCursor("staccato")),
        cycleVibrato: edit(() => c.cycleNoteEffectAtCursor("vibrato")),
        cycleHarmonic: edit(() => c.cycleNoteEffectAtCursor("harmonic")),
        cycleAccent: edit(() => c.cycleNoteEffectAtCursor("accent")),
        cycleTremolo: edit(() => c.cycleTremoloAtCursor()),
        toggleSlideShift: edit(() => c.toggleSlideOutAtCursor(1)),
        toggleSlideLegato: edit(() => c.toggleSlideOutAtCursor(2)),
        toggleTap: edit(() => c.toggleTapAtCursor()),
        cycleGrace: edit(() => c.cycleGraceAtCursor()),

        copyBeat: edit(() => c.copyBeatAtCursor()),
        cutBeat: edit(() => c.cutBeatAtCursor()),
        pasteBeat: edit(() => c.pasteBeatAtCursor()),
        undo: () => session.undo(),
        redo: () => session.redo(),
    };
    return (command, arg = 0) => (table[command] ?? outside[command])?.(arg);
}
