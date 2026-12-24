import type { Samples } from "./mixer.ts";

export const RATE = 44100;

/** Read the 16-bit stereo files that the pipeline writes. */
export function readWav(file: ArrayBuffer): Samples {
    const view = new DataView(file);
    let at = 12;
    let channels = 2;
    while (at + 8 <= file.byteLength) {
        const name = view.getUint32(at);
        const size = view.getUint32(at + 4, true);
        if (name === 0x666d7420) {
            channels = view.getUint16(at + 10, true);
            if (view.getUint32(at + 12, true) !== RATE || view.getUint16(at + 22, true) !== 16) {
                throw new Error("This recording has an unexpected format.");
            }
        } else if (name === 0x64617461) {
            const length = Math.min(size, file.byteLength - at - 8);
            const all = new Int16Array(file.slice(at + 8, at + 8 + (length & ~3)));
            const frames = Math.floor(all.length / channels);
            const left = new Int16Array(frames);
            const right = channels === 1 ? left.slice() : new Int16Array(frames);
            for (let i = 0; i < frames; i++) {
                left[i] = all[i * channels];
                right[i] = all[i * channels + channels - 1];
            }
            return { left, right };
        }
        at += 8 + size + (size & 1);
    }
    throw new Error("This recording has no sound.");
}

/** Read a compressed recording as the browser plays it, into the same samples as its WAV. */
export async function readCompressed(file: ArrayBuffer): Promise<Samples> {
    const sound = await new OfflineAudioContext(2, 1, RATE).decodeAudioData(file);
    const [left, right] = [0, sound.numberOfChannels - 1].map((channel) => {
        const heard = sound.getChannelData(channel);
        const samples = new Int16Array(heard.length);
        for (let i = 0; i < heard.length; i++) {
            samples[i] = Math.max(-32768, Math.min(32767, Math.round(heard[i] * 32768)));
        }
        return samples;
    });
    return { left, right };
}

/** A short tone on every beat, higher on the first beat of a bar. */
export function clickTrack(beats: number[], first: (beat: number) => boolean, seconds: number): Samples {
    const left = new Int16Array(Math.ceil(seconds * RATE));
    beats.forEach((time, n) => {
        const strong = first(n);
        const from = Math.round(time * RATE);
        for (let i = 0; i < 1800; i++) {
            if (from + i >= 0 && from + i < left.length) {
                left[from + i] = (strong ? 20000 : 11000) * Math.exp(-i / 350) * Math.sin((2 * Math.PI * (strong ? 1760 : 1175) * i) / RATE);
            }
        }
    });
    return { left, right: left.slice() };
}
