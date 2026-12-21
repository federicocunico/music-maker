import { describe, expect, test } from "vitest";
import { Mixer, type Samples } from "./mixer.ts";

const RATE = 44100;

function tone(hz: number, seconds: number): Samples {
    const left = Int16Array.from({ length: RATE * seconds }, (_, i) => 12000 * Math.sin((2 * Math.PI * hz * i) / RATE));
    return { left, right: left };
}

/** One sample at full level every half second. */
function ticks(seconds: number): Samples {
    const left = new Int16Array(RATE * seconds);
    for (let i = 0; i < left.length; i += RATE / 2) {
        left[i] = 32767;
    }
    return { left, right: left };
}

function player(sources: Record<string, Samples>, seconds: number): Mixer {
    const mixer = new Mixer();
    mixer.length = RATE * seconds;
    for (const [id, samples] of Object.entries(sources)) {
        mixer.set(id, samples);
        mixer.gain(id, 1);
    }
    mixer.playing = true;
    return mixer;
}

function listen(mixer: Mixer, samples: number): Float32Array {
    const out = new Float32Array(samples);
    const [left, right] = [new Float32Array(128), new Float32Array(128)];
    for (let i = 0; i + 128 <= samples; i += 128) {
        mixer.render(left, right);
        out.set(left, i);
    }
    return out;
}

function frequency(signal: Float32Array): number {
    let crossings = 0;
    for (let i = 1; i < signal.length; i++) {
        crossings += signal[i - 1] < 0 && signal[i] >= 0 ? 1 : 0;
    }
    return (crossings * RATE) / signal.length;
}

describe("Mixer", () => {
    test("two sources stay on the same sample for three minutes", () => {
        const mixer = player({ a: ticks(180), b: ticks(180) }, 180);
        const [left, right] = [new Float32Array(128), new Float32Array(128)];
        let heard = 0;
        for (let block = 0; block < (RATE * 180) / 128; block++) {
            mixer.render(left, right);
            const at = left.findIndex((v) => v > 0.5);
            if (at >= 0 && block > 40) {
                heard++;
                // Both ticks fall on one sample: twice the level, exactly on time.
                expect(left[at]).toBeGreaterThan(1.9);
                expect((block * 128 + at) % (RATE / 2)).toBe(0);
            }
        }
        expect(heard).toBeGreaterThan(355);
    });

    test.each([0.5, 0.75])("at speed %s the pitch stays and the position advances by the speed", (speed) => {
        const mixer = player({ a: tone(220, 6) }, 6);
        mixer.setSpeed(speed);
        listen(mixer, 8192);
        const before = mixer.position;
        const heard = listen(mixer, RATE * 2);
        expect(frequency(heard)).toBeCloseTo(220, -0.5);
        expect((mixer.position - before) / RATE).toBeCloseTo(2 * speed, 2);
        // No dropouts: every 20 ms is about as loud as the rest.
        for (let i = 0; i + 882 < heard.length; i += 882) {
            expect(Math.max(...heard.subarray(i, i + 882))).toBeGreaterThan(0.25);
        }
    });

    test("at half speed ticks are heard where the position says", () => {
        const mixer = player({ a: ticks(60) }, 60);
        mixer.setSpeed(0.5);
        const [left, right] = [new Float32Array(128), new Float32Array(128)];
        const errors: number[] = [];
        for (let block = 0; block < (RATE * 100) / 128; block++) {
            const at = mixer.position;
            mixer.render(left, right);
            const i = left.findIndex((v) => v > 0.7);
            if (i >= 0) {
                const song = at + i * 0.5;
                const tick = Math.round(song / (RATE / 2)) * (RATE / 2);
                errors.push(Math.abs(song - tick) / RATE);
            }
        }
        expect(errors.length).toBeGreaterThan(80);
        expect(Math.max(...errors)).toBeLessThan(0.05);
        expect(errors.reduce((a, b) => a + b) / errors.length).toBeLessThan(0.02);
    });

    test.each([1, 0.5])("a loop repeats at speed %s", (speed) => {
        const mixer = player({ a: tone(220, 10) }, 10);
        mixer.setSpeed(speed);
        mixer.loop = { start: RATE, end: 2 * RATE };
        mixer.seek(RATE);
        const seen: number[] = [];
        for (let i = 0; i < 40; i++) {
            listen(mixer, RATE / 4);
            seen.push(mixer.position / RATE);
        }
        expect(Math.min(...seen)).toBeGreaterThanOrEqual(1);
        expect(Math.max(...seen)).toBeLessThanOrEqual(2);
        expect(mixer.playing).toBe(true);
    });

    test("it stops at the end, and silent sources add nothing", () => {
        const mixer = player({ a: tone(220, 1), b: tone(330, 1) }, 1);
        mixer.gain("b", 0);
        listen(mixer, RATE / 2);
        expect(Math.abs(frequency(listen(mixer, RATE / 4)) - 220)).toBeLessThan(5);
        listen(mixer, RATE);
        expect(mixer.playing).toBe(false);
    });
});
