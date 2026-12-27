/** The tab as sound, made by alphaTab's synthesizer and placed on the time of the recording, or of the
 * sheet when there is none. */
import * as alphaTab from "@coderline/alphatab";
import type { Samples } from "../playback/mixer.ts";
import { RATE } from "../playback/wav.ts";
import type { Score } from "./notes.ts";

let font: Promise<Uint8Array> | null = null;

function soundFont(): Promise<Uint8Array> {
    font ??= (async () => {
        const answer = await fetch("/soundfont/sonivox.sf3");
        if (!answer.ok) {
            font = null;
            throw new Error("The sounds for the tab could not be loaded.");
        }
        return new Uint8Array(await answer.arrayBuffer());
    })();
    return font;
}

/**
 * Play one track, each bar once: the cursor and the bar times know no repeats. Every bar
 * gets the tempo that makes it last as long as it does in the recording. alphaTab can also
 * follow sync points by itself, but it was up to 0.15 s off in a song with a changing tempo.
 */
export async function synthesize(api: alphaTab.AlphaTabApi, score: Score, track: number, times: number[], seconds: number): Promise<Samples> {
    const options = new alphaTab.synth.AudioExportOptions();
    options.soundFonts = [await soundFont()];
    options.sampleRate = RATE;
    options.useSyncPoints = false;
    if (api.score !== score) {
        throw new Error("The tab changed while it was being played.");
    }
    const { tracks, masterBars } = score;
    tracks.forEach((_, i) => options.trackVolume.set(i, i === track ? 1 : 0));

    const written = masterBars.map(({ tempoAutomations, repeatCount, alternateEndings, directions }) => ({ tempoAutomations, repeatCount, alternateEndings, directions }));
    let started: ReturnType<typeof api.exportAudio>;
    try {
        masterBars.forEach((bar, i) => {
            const bpm = (bar.calculateDuration() / 960) * (60 / (times[i + 1] - times[i]));
            const tempoAutomations = [alphaTab.model.Automation.buildTempoAutomation(false, 0, bpm, 0)];
            Object.assign(bar, { tempoAutomations, repeatCount: 0, alternateEndings: 0, directions: null });
        });
        // The notes are read before the first wait, so the score can be put back at once.
        started = api.exportAudio(options);
    } finally {
        masterBars.forEach((bar, i) => Object.assign(bar, written[i]));
    }
    const exporter = await started;

    const left = new Int16Array(Math.ceil(seconds * RATE));
    const right = new Int16Array(left.length);
    let at = Math.round(times[0] * RATE);
    try {
        for (let chunk = await exporter.render(10_000); chunk && at < left.length; chunk = await exporter.render(10_000)) {
            const { samples } = chunk;
            for (let i = 0; i + 1 < samples.length; i += 2, at++) {
                if (at >= 0 && at < left.length) {
                    left[at] = Math.max(-1, Math.min(1, samples[i])) * 32767;
                    right[at] = Math.max(-1, Math.min(1, samples[i + 1])) * 32767;
                }
            }
        }
    } finally {
        exporter.destroy();
    }
    return { left, right };
}
