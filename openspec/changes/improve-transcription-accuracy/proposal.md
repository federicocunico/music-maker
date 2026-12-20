# Proposal

## Why

Exploration could only measure how much models agree, not how often they are right, and no reference tab exists for the sample song. Once the studio makes correction practical, corrected bars can serve as a reference, and accuracy improvements can be judged by evidence.

Depends on `add-transcription-pipeline` and `add-review-studio`.

## What Changes

- Let the user mark corrected bars as a reference, and measure the pipeline against them.
- Tune the number of passes, thresholds and voting using that measurement.
- Use repeated passages to point out suspicious notes and suggest alternatives.
- Let the user transcribe a selected passage again with different settings.
- Suggest playing techniques: bends, slides, hammer-ons and pull-offs, vibrato and palm mute.
- Propose a split into guitar 1 and guitar 2 when a recording contains several guitars.

Out of scope: training models, and using a language model to choose notes. The latter can be reconsidered once there is a measurement to judge it by.

## Capabilities

### New Capabilities
- `transcription-evaluation`: reference passages and accuracy measurement.
- `note-refinement`: suggestions from repetition and repeated transcription of a passage.
- `playing-techniques`: suggested articulations on fretted tracks.
- `guitar-part-separation`: splitting several guitars into separate parts.

### Modified Capabilities

None.

## Impact

- New evaluation command and Makefile target, and new stages between consensus and arrangement.
- New suggestion types in the studio.
- References derived from commercial songs stay in the local workspace.
