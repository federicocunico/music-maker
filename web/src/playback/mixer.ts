/**
 * Mixes every source from one shared position, so sources cannot drift apart.
 * At full speed the samples are copied as they are. At other speeds the mixed
 * signal is stretched with WSOLA: overlapping windows, each moved a little so
 * that it continues the waveform of the one before. The pitch stays the same.
 *
 * No browser API is used here; worklet.ts connects this to the sound card.
 */

/** Stereo, 16 bits, at the sample rate of the output. */
export interface Samples {
    left: Int16Array;
    right: Int16Array;
}

interface Source extends Samples {
    gain: number;
    target: number;
}

const WINDOW = 3072; // 70 ms at 44.1 kHz: long enough for a low bass string
const HOP = WINDOW / 2;
const SEEK = 1024; // how far a window may move, about one period of the lowest notes
const COARSE = 8;
const FADE = 256; // joins the end of a loop to its start
const GLIDE = 0.004; // per sample, so a volume change has no click

export class Mixer {
    position = 0;
    playing = false;
    speed = 1;
    loop: { start: number; end: number } | null = null;
    /** Playback stops here. */
    length = 0;

    private sources = new Map<string, Source>();
    private window = Float32Array.from({ length: WINDOW }, (_, i) => 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / WINDOW));
    private ready: [Float32Array, Float32Array] = [new Float32Array(HOP), new Float32Array(HOP)];
    private tail: [Float32Array, Float32Array] = [new Float32Array(HOP), new Float32Array(HOP)];
    private read = HOP;
    /** Where the last window was really taken, or null when there is nothing to continue. */
    private last: number | null = null;
    private frame: [Float32Array, Float32Array] = [new Float32Array(WINDOW), new Float32Array(WINDOW)];
    private probe: [Float32Array, Float32Array] = [new Float32Array(HOP + 2 * SEEK), new Float32Array(HOP + 2 * SEEK)];
    private wanted: [Float32Array, Float32Array] = [new Float32Array(HOP), new Float32Array(HOP)];

    set(id: string, samples: Samples | null): void {
        const old = this.sources.get(id);
        if (samples) {
            this.sources.set(id, { ...samples, gain: 0, target: old?.target ?? 0 });
        } else {
            this.sources.delete(id);
        }
    }

    gain(id: string, value: number): void {
        const source = this.sources.get(id);
        if (source) {
            source.target = value;
        }
    }

    seek(position: number): void {
        this.position = Math.max(0, Math.min(position, this.length));
        this.restart();
    }

    setSpeed(speed: number): void {
        this.speed = speed;
        this.restart();
    }

    private restart(): void {
        this.last = null;
        this.read = HOP;
        this.tail[0].fill(0);
        this.tail[1].fill(0);
    }

    /** Fill the output. Returns false when the song has ended. */
    render(left: Float32Array, right: Float32Array): boolean {
        if (!this.playing) {
            left.fill(0);
            right.fill(0);
            return true;
        }
        if (this.speed === 1) {
            this.copy(left, right);
        } else {
            this.stretch(left, right);
        }
        if (!this.loop && this.position >= this.length) {
            this.playing = false;
            return false;
        }
        return true;
    }

    /** Sum all sources from ``start``, without moving. Silence outside the song. */
    private mix(start: number, left: Float32Array, right: Float32Array, moveGains: boolean): void {
        left.fill(0);
        right.fill(0);
        const from = Math.round(start);
        for (const source of this.sources.values()) {
            if (source.gain === 0 && source.target === 0) {
                continue;
            }
            let gain = source.gain;
            const first = Math.max(0, -from);
            const last = Math.min(left.length, source.left.length - from);
            for (let i = first; i < last; i++) {
                if (moveGains && gain !== source.target) {
                    const step = source.target - gain;
                    gain = Math.abs(step) < 0.001 ? source.target : gain + step * GLIDE;
                }
                left[i] += (source.left[from + i] / 32768) * gain;
                right[i] += (source.right[from + i] / 32768) * gain;
            }
            if (moveGains) {
                source.gain = last > first ? gain : source.target;
            }
        }
    }

    private copy(left: Float32Array, right: Float32Array): void {
        this.mix(this.position, left, right, true);
        const loop = this.loop;
        this.position += left.length;
        if (!loop || this.position < loop.end - FADE) {
            return;
        }
        // Blend towards what comes before the loop start, then continue from there.
        const length = loop.end - loop.start;
        const begin = this.position - left.length;
        if (begin >= loop.end) {
            this.position = loop.start;
            return;
        }
        const [otherLeft, otherRight] = [new Float32Array(left.length), new Float32Array(right.length)];
        this.mix(begin - length, otherLeft, otherRight, false);
        for (let i = 0; i < left.length; i++) {
            const t = Math.min(1, Math.max(0, (begin + i - (loop.end - FADE)) / FADE));
            left[i] = left[i] * (1 - t) + otherLeft[i] * t;
            right[i] = right[i] * (1 - t) + otherRight[i] * t;
        }
        if (this.position >= loop.end) {
            this.position -= length;
        }
    }

    private stretch(left: Float32Array, right: Float32Array): void {
        for (let i = 0; i < left.length; i++) {
            if (this.read === HOP) {
                this.next();
            }
            left[i] = this.ready[0][this.read];
            right[i] = this.ready[1][this.read];
            this.read++;
            this.position += this.speed;
        }
        if (this.loop && this.position >= this.loop.end) {
            this.position -= this.loop.end - this.loop.start;
        }
    }

    /** Prepare the next half window of output. */
    private next(): void {
        const loop = this.loop;
        let at = this.position;
        if (loop && at >= loop.end) {
            at = this.position = at - (loop.end - loop.start);
        }
        if (this.last !== null) {
            at = this.bestStart(at, this.last + HOP);
        }
        this.mix(at, this.frame[0], this.frame[1], true);
        for (let c = 0; c < 2; c++) {
            const { [c]: frame } = this.frame;
            const { [c]: tail } = this.tail;
            const { [c]: ready } = this.ready;
            for (let i = 0; i < HOP; i++) {
                // The first window has nothing to overlap with, so it starts at full level.
                const rise = this.last === null ? 1 : this.window[i];
                ready[i] = tail[i] + frame[i] * rise;
                tail[i] = frame[HOP + i] * this.window[HOP + i];
            }
        }
        this.last = at;
        this.read = 0;
    }

    /** The start near ``at`` whose sound best continues the one that would follow. */
    private bestStart(at: number, natural: number): number {
        this.mix(natural, this.wanted[0], this.wanted[1], false);
        this.mix(at - SEEK, this.probe[0], this.probe[1], false);
        const score = (shift: number, step: number): number => {
            let dot = 0;
            let energy = 1e-9;
            for (let i = 0; i < HOP; i += step) {
                const a = this.wanted[0][i] + this.wanted[1][i];
                const b = this.probe[0][shift + i] + this.probe[1][shift + i];
                dot += a * b;
                energy += b * b;
            }
            return dot / Math.sqrt(energy);
        };
        let best = SEEK;
        let top = -Infinity;
        for (let shift = 0; shift <= 2 * SEEK; shift += COARSE) {
            const s = score(shift, COARSE);
            if (s > top) {
                [top, best] = [s, shift];
            }
        }
        const center = best;
        top = -Infinity;
        for (let shift = Math.max(0, center - COARSE); shift <= Math.min(2 * SEEK, center + COARSE); shift++) {
            const s = score(shift, 2);
            if (s > top) {
                [top, best] = [s, shift];
            }
        }
        return Math.round(at) - SEEK + best;
    }
}
