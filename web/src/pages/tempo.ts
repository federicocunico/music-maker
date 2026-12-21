/** Beats per minute from taps. A pause of two seconds starts again. */
export class TapTempo {
    private times: number[] = [];

    tap(now: number): number | null {
        if (this.times.length && now - this.times[this.times.length - 1] > 2) {
            this.times = [];
        }
        this.times.push(now);
        this.times = this.times.slice(-12);
        if (this.times.length < 4) {
            return null;
        }
        return (60 * (this.times.length - 1)) / (now - this.times[0]);
    }
}

/**
 * Fingers are less exact than the detected beat. When the taps are close to a
 * simple multiple of it, the exact multiple is meant.
 */
export function snapTempo(tapped: number, detected: number): { bpm: number; factor: number | null } {
    const factor = [1, 2, 0.5, 1.5, 2 / 3, 3, 1 / 3].find((f) => Math.abs(tapped / (detected * f) - 1) < 0.06) ?? null;
    return { bpm: factor ? detected * factor : tapped, factor };
}
