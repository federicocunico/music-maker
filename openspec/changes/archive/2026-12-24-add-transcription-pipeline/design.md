# Design

## Context

Greenfield repository. Target machine: Windows 11, RTX 3090 (24 GB), `uv`, Node 22, ffmpeg, GNU Make 3.81 (GnuWin32). Motivation is in proposal.md.

Throwaway tests on `data/6_Pacco.mp3` (2:35; guitar, bass, drums, voice, winds) gave the figures below. There is no reference tab, so they measure consistency and audio support, **not accuracy**. "Support" is the share of notes with a local spectral peak at their pitch just after onset; pitch-shifted control notes score 0.15.

| Finding | Evidence |
|---|---|
| Constant tempo | 122.0 BPM fits 887 drum onsets; beat_this downbeats are wrong in the intro and ending |
| Separation is fast | BS-RoFormer SW 25 s, DrumSep 23 s, lead/backing vocals 95 s |
| Stems do not equal instruments | At 94-107 s the guitar stem is at -77 dB while Demucs hears guitar at -30 dB |
| MuScriptor large on the mix | About 265 s per pass; bass agrees 0.80 between two passes |
| Instrument labels are unstable | Without conditioning, much of the first 30 s is labelled piano |
| Winds are duplicated | Trumpet, sax and trombone often carry identical notes; merging same-pitch duplicates across all instruments cuts 3832 raw notes to 3023 |
| Silent stems cause invented notes | About 300 notes per 10 s where the guitar stem is silent |
| Stem passes have looser timing | Alignment to the sixteenth grid: bass 0.59 on the stem, 0.88 on the mix |
| Voting works | Support 0.55 / 0.73 / 0.86 for notes found by 1 / 2 / 3 passes |
| Vocals are weak | Mix and stem agree 0.41; support 0.50 |
| Drums | MuScriptor vs ADTOF: kick 0.94, snare 0.80, hi-hat 0.76, toms 0.39 |
| `.gp` export | alphaTab 1.8.0 in Node round-trips 5-string bass, drums, bends, embedded MP3 and sync points |
| One environment | All Python dependencies resolve together on 3.12 with torch 2.11 cu128 |

## Goals / Non-Goals

**Goals:**
- Favour correct notes over correct instrument labels.
- Keep every stage inspectable as files, and reusable by the later web interface.
- Same behaviour from terminal and, later, from the browser.

**Non-Goals:**
- Training or fine-tuning models.
- macOS support and CPU-only performance. CPU may work but is untested.
- A plugin system for models. Adapters are plain functions with one shared output type.

## Decisions

### Layout

```
pyproject.toml  uv.lock  .python-version   Makefile  README.md
src/music_maker/
  cli.py  doctor.py  project.py  pipeline.py  decisions.py  types.py
  stages/ ingest separate rhythm transcribe consensus arrange export
  models/ separator muscriptor crnn adtof beats
exporter/   package.json  export.mjs      (Node, alphaTab 1.8.0 pinned)
tests/
workspace/<song>/                         (git-ignored)
```

### Stages and checkpoints

```
ingest -> separate -> [LINEUP] -> rhythm -> [RHYTHM] -> transcribe
       -> consensus -> arrange -> [PARTS] -> export
```

A stage is a function from input files plus settings to output files. Each writes to a temporary folder that is renamed on success, with a manifest holding a hash of inputs, settings, relevant decisions, model id and stage version. This gives caching, resuming and partial reruns without a workflow engine. Snakemake and Prefect were considered, but they add concepts for seven local steps.

Checkpoints are data, not prompts: a stage writes `proposals/<name>.json` (value, alternatives, reasons), the user's answer goes to `decisions.json`, and the pipeline returns "waiting for <name>". The terminal and the later web interface are two front ends for the same files. Automatic mode uses the proposal without writing a decision, so a later guided run still asks.

The lineup comes before transcription because it conditions MuScriptor. Changing it therefore reruns transcription; changing rhythm or parts does not.

### Transcription: mix first, label later

Quality mode runs three MuScriptor large passes:
1. full mix, no conditioning;
2. full mix, restricted to the confirmed lineup;
3. stems (bass; guitar + other + piano together; vocals), gated by stem activity.

The lineup becomes a short list of typical labels, passed in the order of the model's vocabulary. Both matter. Measured on the sample song, as agreement (F1) with other evidence, not accuracy:

| Labels asked for | Order | Vocal notes | Bass vs free pass | Chords vs free pass | Snare vs ADTOF |
| --- | --- | --- | --- | --- | --- |
| 19, every compatible one | alphabetical | 0 | 0.66 | 0.57 | 0.74 |
| 19 | vocabulary | 346 | 0.53 | 0.61 | 0.77 |
| 11, typical ones | alphabetical | 0 | 0.80 | 0.67 | 0.80 |
| 11 (chosen) | vocabulary | 353 | 0.75 | 0.67 | 0.81 |

Labels that were not asked for are still recognised when another pass reports them.

Guitar and other are summed because the separator moves guitar between them. Passes run one model at a time, in bfloat16, releasing GPU memory between models. Fast mode runs pass 2 only.

Alternative considered: one transcriber per stem, the common approach. Rejected as primary because of looser timing, invented notes in silence and unstable stem identity.

### Consensus

Detections with the same pitch and onsets within 50 ms become one note, with the median onset of the mix passes. Labels are kept as evidence. Confidence combines votes and audio support. Default rule: accept with at least two votes, or one vote plus audio support; everything else is a candidate. The rule lives in one place so `improve-transcription-accuracy` can tune it against a reference.

Audio support counts harmonics as support, so it does not catch octave errors. It is a secondary signal only.

Drums use a vote between MuScriptor and ADTOF, with DrumSep onsets as a third voter and for splitting crash and ride.

### Attribution

Each note is scored against the lineup using model labels, energy at its harmonics in each stem, and pitch range. Scores are smoothed over each bar so a phrase is not split note by note. Close scores become questions at the parts checkpoint. Wind classes collapse into one part.

### Rhythm

beat_this gives beats; a constant tempo is fitted by maximizing the alignment of drum onsets. If the residual is small the grid is constant, otherwise beats are followed. The downbeat phase is a vote over the stable part of the song, so a wrong intro cannot shift it.

### Quantization and fingering

Each beat picks the grid (sixteenths or triplets) with the lowest timing error, with a small penalty for changing grid. Fingering is a shortest path over positions (Viterbi): cost is hand movement, span, and string changes; open strings are cheap. Tuning presets are scored by coverage of reliable notes. Published learned models either ship no code (TART) or exclude electric guitar (Noise2Fret).

### Export through alphaTab

Python writes a neutral `score.json`; `exporter/export.mjs` builds the alphaTab model and writes `.gp` with embedded audio and one sync point per bar. PyGuitarPro was rejected: it stops at GP5 and cannot embed audio. Node is needed anyway for the web interface.

Every file is read back and compared with the score before it is delivered. This caught two alphaTab details: drum notes refer to an index in the track's own sound list, so the list must be written explicitly (otherwise the drums open as bongos and whistles), and the AlphaTex importer restarts alphaTab's internal ids, so it must run before a score is built.

### Tooling

`uv` with a committed lock file and the cu128 index; `audioread` is declared explicitly because audio-separator imports it without requiring it on Python 3.12. Git dependencies are pinned to commits. Make recipes are single commands with no shell syntax, because GnuWin32 make may use either `cmd` or `sh`. The README lists the equivalent `uv run music-maker ...` command for each target.

## Risks / Trade-offs

- [No accuracy measurement yet] -> Confidence is shown as agreement, never as a percentage of correctness. `improve-transcription-accuracy` adds a reference.
- [All passes share one model and may share its errors] -> Audio support is an independent check; candidates and confidence stay visible.
- [15-20 minutes per song in quality mode] -> Fast mode, stage caching, progress with time remaining.
- [MuScriptor weights are gated and non-commercial] -> Environment check, README note, fallback models.
- [Community checkpoints may disappear or be unsafe pickles] -> Record and verify SHA-256, and load with weights-only deserialization. A checkpoint that needs full unpickling is not used without review. Checked on torch 2.11:

| Checkpoint | How it loads |
| --- | --- |
| BS-Roformer-SW, karaoke frazer/becruily, DrumSep MDX23C, Wind_Inst (audio-separator) | weights only |
| Beat This! final0 | weights only |
| ADTOF (inside the package) | weights only (torch default) |
| MuScriptor large | safetensors, no pickle |
| CRNN bass, guitar and piano (fallback) | the library asks for full unpickling; forced to weights only, allowing NumPy array reconstruction |
- [Embedded recordings are copyrighted] -> `data/` media and `workspace/` are git-ignored; audio-free export is available for sharing.
- [`.gp` files validated only through alphaTab] -> A manual check in Guitar Pro or another reader is a task.

### Revision after the first listening: voting measured on known songs

The user found the rhythm messy, and correcting a tab by hand to obtain a reference is too much work. BabySlakh (synthesized songs with exact notes) is used instead: `scripts/benchmark.py` and `scripts/score.py` (now `music-maker evaluate --dataset babyslakh`), 60 seconds each of Track00006, 10, 11 and 16. Tracks 3, 7, 13 and 14 were left out because kick and snare show that their audio and MIDI do not match.

| Average F1 | First version | Now |
| --- | --- | --- |
| notes (pitch, 50 ms) | 0.642 | 0.667 |
| drums | 0.484 | 0.700 |
| written rhythm (pitch on the right sixteenth) | 0.640 | 0.658 |

- The stems pass places notes up to 100 ms away (41% of voice notes by more than 50 ms), which wrote the same note twice. It now only votes.
- A note heard by one pass is wrong more often than right, whatever its support in the audio. Two votes are required.
- A pass with the five-second windows moved by 2.5 s was added. Five, six and seven passes were tried and were not better than four.
- Requiring ADTOF or the separated pieces to confirm drums removed most real hi-hats. Every pass now counts, and an uncertain hit is kept when a nearby bar repeats it.
- Tried and rejected: attack energy at the pitch, octave and held-note features with logistic regression or boosted trees (validated across songs), repetition for pitched notes, and moving bar lines in the first 30 seconds (the groove and the crashes confirm the grid, the beat detector is wrong there).

Limits: four synthesized songs without vocals, possibly seen by MuScriptor in training, and the same songs were used to choose the rules. The figures compare versions; they do not predict accuracy on a real recording.
