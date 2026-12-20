# Design

## Context

See the measurements in the design of `add-transcription-pipeline`. Relevant here: no reference exists; votes correlate with audio support (0.55 / 0.73 / 0.86); the sample bass riff keeps its notes across bars 7-13, but only about 25% of notes match in both pitch and sixteenth position between bars, so repetition must tolerate timing errors. The sample song has one guitar and cannot validate guitar splitting.

## Goals / Non-Goals

**Goals:**
- Measure before tuning, and keep only what improves the measurement.
- Suggestions instead of silent corrections.

**Non-Goals:**
- A public benchmark.
- Guaranteed separation of doubled or centre-panned guitars.

## Decisions

### Reference and metrics
A reference is a frozen copy of selected bars in `workspace/<song>/reference/`, or an imported `.gp` aligned to the bar grid. Metrics use `mir_eval` with a 50 ms onset tolerance, computed on detected times before quantization and on notated positions after it, so the two sources of error stay separate. Octave errors are counted separately because audio support cannot see them.

The first reference is 16 bars of the sample song. Bars are corrected from a draft, which favours the pipeline that produced the draft; the correction guide therefore asks to listen to each stem and review candidates too. GuitarSet is added as a second check with different material, using its published annotations.

### Tuning
Only a few values are tuned: number of passes, acceptance rule, audio-support weight, drum votes. A change becomes the default only if it improves F1 on the references without lowering any track by more than 2 points. With so few songs, learned weights would overfit.

### Repetition
Bars are compared by aligning pitch sequences with a tolerance of one sixteenth, then grouped by similarity. Within a group, weighted voting over accepted notes and candidates gives suggestions. They stay suggestions because variations are common in real music.

### Techniques
Pitch contours come from the stem, tracked around each known note: rise and hold for bends, glides for slides, periodic modulation for vibrato, missing attack for hammer-ons and pull-offs, short decay with little high-frequency content for palm mutes. Classical features are chosen first because TART's classifier has no published code and its figures are in-distribution. Contours are unreliable in dense chords, so suggestions are limited to notes with a clear contour.

### Guitar parts
Notes are grouped into phrases; each gets stereo position, tone and register features from the guitar + other sum at its harmonics. Constrained clustering uses the number of guitars from the lineup and keeps continuity between phrases. Lead/rhythm separation models were considered, but no open one with available weights and published results was found.

## Risks / Trade-offs

- [One-song reference misleads tuning] -> Warning in reports, GuitarSet as a second check, few tuned values.
- [Suggestions overwhelm the user] -> Ordered by confidence, with filters and per-technique switches.
- [Guitar splitting fails on mono or doubled parts] -> Marked as ambiguous, never forced.
