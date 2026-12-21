/** Runs the mixer on the audio thread. */
import { Mixer } from "./mixer.ts";

declare const currentTime: number;
declare class AudioWorkletProcessor {
    readonly port: MessagePort;
}
declare function registerProcessor(name: string, processor: new () => AudioWorkletProcessor): void;

/** Every how many blocks of 128 samples the position is reported. */
const REPORT = 8;

class MixerProcessor extends AudioWorkletProcessor {
    private mixer = new Mixer();
    private block = 0;
    private open = true;

    constructor() {
        super();
        this.port.onmessage = ({ data }) => {
            const m = this.mixer;
            switch (data.type) {
                case "source":
                    m.set(data.id, data.samples);
                    if (data.samples) {
                        m.gain(data.id, data.gain);
                    }
                    break;
                case "gain":
                    m.gain(data.id, data.value);
                    break;
                case "length":
                    m.length = data.value;
                    break;
                case "play":
                    m.playing = true;
                    break;
                case "pause":
                    m.playing = false;
                    break;
                case "seek":
                    m.seek(data.value);
                    break;
                case "speed":
                    m.setSpeed(data.value);
                    break;
                case "loop":
                    m.loop = data.value;
                    break;
                case "close":
                    this.open = false;
                    break;
            }
            this.report(data.ticket);
        };
    }

    private report(ticket?: number): void {
        const { position, playing } = this.mixer;
        this.port.postMessage({ position, playing, time: currentTime, ticket });
    }

    process(_: Float32Array[][], outputs: Float32Array[][]): boolean {
        const [left, right] = outputs[0];
        const going = this.mixer.render(left, right);
        if (!going || (this.mixer.playing && this.block++ % REPORT === 0)) {
            this.report();
        }
        return this.open;
    }
}

registerProcessor("mixer", MixerProcessor);
