/**
 * Plays a song. One instance belongs to one open song; every screen uses it, so
 * a stem that was loaded once plays at once everywhere.
 */
import { reactive } from "vue";
import type { Samples } from "./mixer.ts";
import { RATE, readCompressed, readWav } from "./wav.ts";
import workletUrl from "./worklet.ts?worker&url";

export interface PlayerState {
    playing: boolean;
    /** Seconds. */
    position: number;
    speed: number;
    loop: { start: number; end: number } | null;
    loading: string[];
    error: string | null;
}

class Unread extends Error {
    constructor(readonly status: number, why?: string) {
        super(why ?? "This recording could not be read.");
    }
}

async function get(url: string): Promise<ArrayBuffer> {
    const answer = await fetch(url);
    if (!answer.ok) {
        throw new Unread(answer.status, (await answer.json().catch(() => null))?.detail);
    }
    return answer.arrayBuffer();
}

/** Null when the server cannot compress or this browser cannot play it. Any other trouble would
 * meet the original too, which is ten times as large. */
export async function small(url: string): Promise<Samples | null> {
    const file = await get(url).catch((e) => {
        if (e instanceof Unread && e.status === 501) {
            return null;
        }
        throw e;
    });
    return file && readCompressed(file).catch(() => null);
}

export class Player {
    readonly state: PlayerState = reactive({ playing: false, position: 0, speed: 1, loop: null, loading: [], error: null });

    private context: AudioContext | null = null;
    private node: AudioWorkletNode | null = null;
    private starting: Promise<AudioWorkletNode> | null = null;
    private gains = new Map<string, number>();
    private loaded = new Set<string>();
    private pending = new Map<string, Promise<void>>();
    private makers = new Map<string, () => Promise<Samples>>();
    /** The last report of the audio thread. */
    private report = { position: 0, time: 0 };
    private ticket = 0;
    private frame = 0;
    private closed = false;

    constructor(private seconds: number) {}

    get duration(): number {
        return this.seconds;
    }

    /** A tab without a recording is as long as what is written in it, which editing changes. */
    setDuration(seconds: number): void {
        if (seconds === this.seconds) {
            return;
        }
        this.seconds = seconds;
        this.send({ type: "length", value: Math.round(seconds * RATE) });
        if (this.state.position > seconds) {
            this.seek(seconds);
        }
    }

    /** The sound card starts at the first click, as browsers require. */
    private start(): Promise<AudioWorkletNode> {
        this.starting ??= (async () => {
            const context = new AudioContext({ sampleRate: RATE, latencyHint: "interactive" });
            this.context = context;
            await context.audioWorklet.addModule(workletUrl);
            const node = new AudioWorkletNode(context, "mixer", { numberOfInputs: 0, outputChannelCount: [2] });
            node.port.onmessage = ({ data }) => this.heard(data);
            node.connect(context.destination);
            this.node = node;
            this.send({ type: "length", value: Math.round(this.duration * RATE) });
            this.send({ type: "speed", value: this.state.speed });
            this.send({ type: "loop", value: this.samples(this.state.loop) });
            this.send({ type: "seek", value: this.state.position * RATE });
            return node;
        })();
        return this.starting;
    }

    private send(message: Record<string, unknown>, transfer: Transferable[] = []): void {
        this.node?.port.postMessage({ ...message, ticket: ++this.ticket }, transfer);
    }

    private heard(data: { position: number; playing: boolean; time: number; ticket?: number }): void {
        // Reports sent before the latest command describe the past.
        if (data.ticket !== undefined && data.ticket !== this.ticket) {
            return;
        }
        this.report = { position: data.position / RATE, time: data.time };
        if (this.state.playing && !data.playing && data.ticket === undefined) {
            this.state.playing = false;
            this.state.position = this.report.position >= this.duration - 0.01 ? 0 : this.report.position;
            this.send({ type: "seek", value: this.state.position * RATE });
        }
    }

    /** Follow the sound that leaves the speakers now, not the one being prepared. */
    private follow = (): void => {
        const { context, state } = this;
        if (!state.playing || !context) {
            return;
        }
        const latency = context.outputLatency || context.baseLatency || 0;
        let position = this.report.position + (context.currentTime - this.report.time - latency) * state.speed;
        if (state.loop && position < state.loop.start && this.report.position >= state.loop.start) {
            position += state.loop.end - state.loop.start;
        }
        state.position = Math.max(0, Math.min(position, this.duration));
        this.frame = requestAnimationFrame(this.follow);
    };

    // --- sources ---

    /** A file that is fetched the first time it is heard: the `compressed` one if it is given and can be. */
    file(id: string, url: string, compressed?: string): void {
        if (!this.makers.has(id)) {
            this.make(id, async () => (compressed && (await small(compressed))) || readWav(await get(url)));
        }
    }

    /**
     * Sound that is made the first time it is heard. Calling this again replaces
     * it: the old sound goes on until the new one is ready.
     */
    make(id: string, maker: () => Promise<Samples>): void {
        this.makers.set(id, maker);
        this.loaded.delete(id);
        if (this.state.playing && this.gains.get(id)) {
            void this.load(id);
        }
    }

    /** Sound made in the browser. It replaces an earlier one with the same name. */
    async samples16(id: string, samples: Samples): Promise<void> {
        await this.start();
        if (this.closed) {
            return;
        }
        this.send({ type: "source", id, samples, gain: this.gains.get(id) ?? 0 }, [samples.left.buffer, samples.right.buffer]);
        this.loaded.add(id);
    }

    has(id: string): boolean {
        return this.loaded.has(id);
    }

    private load(id: string): Promise<void> {
        if (this.loaded.has(id) || !this.makers.has(id)) {
            return Promise.resolve();
        }
        let job = this.pending.get(id);
        if (!job) {
            this.state.loading.push(id);
            job = (async () => {
                try {
                    let maker: (() => Promise<Samples>) | undefined;
                    while (maker !== this.makers.get(id) && !this.closed) {
                        maker = this.makers.get(id)!;
                        await this.samples16(id, await maker());
                    }
                    this.state.error = null;
                } catch (e) {
                    this.state.error = e instanceof Error ? e.message : String(e);
                } finally {
                    this.pending.delete(id);
                    this.state.loading.splice(this.state.loading.indexOf(id), 1);
                }
            })();
            this.pending.set(id, job);
        }
        return job;
    }

    /** The volume of each source, 0 to 1. Sources that are not named are silent. */
    mix(volumes: Record<string, number>): void {
        for (const id of new Set([...this.gains.keys(), ...Object.keys(volumes)])) {
            const value = volumes[id] ?? 0;
            if (this.gains.get(id) !== value) {
                this.gains.set(id, value);
                this.send({ type: "gain", id, value });
            }
        }
        if (this.state.playing) {
            void this.loadAudible();
        }
    }

    private loadAudible(): Promise<unknown> {
        return Promise.all([...this.gains].filter(([, gain]) => gain > 0).map(([id]) => this.load(id)));
    }

    // --- transport ---

    async play(): Promise<void> {
        const node = this.start();
        await this.context?.resume();
        await node;
        await this.loadAudible();
        if (this.closed || this.state.playing) {
            return;
        }
        if (this.state.position >= this.duration - 0.05) {
            this.seek(0);
        }
        this.report = { position: this.state.position, time: this.context!.currentTime };
        this.state.playing = true;
        this.send({ type: "play" });
        cancelAnimationFrame(this.frame);
        this.frame = requestAnimationFrame(this.follow);
    }

    pause(): void {
        if (this.state.playing) {
            this.state.playing = false;
            this.send({ type: "pause" });
            this.send({ type: "seek", value: this.state.position * RATE });
        }
    }

    toggle(): void {
        if (this.state.playing) {
            this.pause();
        } else {
            void this.play();
        }
    }

    seek(seconds: number): void {
        const position = Math.max(0, Math.min(seconds, this.duration));
        this.state.position = position;
        this.report = { position, time: this.context?.currentTime ?? 0 };
        this.send({ type: "seek", value: position * RATE });
    }

    setSpeed(speed: number): void {
        this.state.speed = speed;
        this.report = { position: this.state.position, time: this.context?.currentTime ?? 0 };
        this.send({ type: "speed", value: speed });
        if (this.state.playing) {
            this.seek(this.state.position);
        }
    }

    setLoop(loop: { start: number; end: number } | null): void {
        this.state.loop = loop;
        this.send({ type: "loop", value: this.samples(loop) });
        if (loop && (this.state.position < loop.start || this.state.position >= loop.end)) {
            this.seek(loop.start);
        }
    }

    private samples(loop: { start: number; end: number } | null) {
        return loop && { start: Math.max(0, Math.round(loop.start * RATE)), end: Math.min(Math.round(loop.end * RATE), Math.round(this.duration * RATE)) };
    }

    close(): void {
        this.closed = true;
        this.state.playing = false;
        cancelAnimationFrame(this.frame);
        this.send({ type: "close" });
        void this.context?.close();
        this.node = null;
    }
}
