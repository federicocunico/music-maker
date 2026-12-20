# Tasks

## 1. Measurement

- [ ] 1.1 Implement marking and importing references in the terminal and studio; verify a reference does not change when the tab is edited later
- [ ] 1.2 Implement metrics with and without tracks, octave errors, and times before and after quantization; verify with constructed cases for wrong track, wrong octave and late onset
- [ ] 1.3 Implement configuration comparison, `music-maker evaluate` and `make evaluate`; verify the table and the single-song warning, and document the commands in the README
- [ ] 1.4 Move the BabySlakh comparison from `scripts/` into `music-maker evaluate`, with songs other than the four used for tuning; verify a first report exists without any manual correction
- [ ] 1.5 Add a GuitarSet subset as an optional download; verify evaluation runs on it

## 2. Tuning

- [ ] 2.1 Compare fast and quality modes, each pass alone and their combinations; record the results in `docs/evaluation.md`
- [ ] 2.2 Tune the acceptance rule, audio-support weight and drum votes; verify the new defaults meet the rule in the design, or keep the old ones and record why

## 3. Repetition and second attempts

- [ ] 3.1 Implement detection of repeated passages; verify on a synthetic riff with injected timing and pitch errors, and on the sample bass riff
- [ ] 3.2 Implement suggestions with supporting bars and remembered rejections; verify that nothing changes without confirmation, and measure how many suggestions are right on the reference
- [ ] 3.3 Implement repeated transcription of a range and the comparison in the studio; verify only the selected range can change

## 4. Playing techniques

- [ ] 4.1 Implement contours and technique suggestions; verify each technique on isolated examples and report precision per technique
- [ ] 4.2 Connect suggestions to fingering, studio switches and export; verify impossible techniques are not suggested and accepted ones survive reading the `.gp` back

## 5. Several guitars

- [ ] 5.1 Assemble test material with two guitars: synthetic panned, centred and doubled mixes, plus one real song chosen by the user; verify the true division is known for the synthetic ones
- [ ] 5.2 Implement the division and ambiguous passages; verify on that material and record the results, including failures
- [ ] 5.3 Implement swap, merge and reassign by range in the studio; verify notes are unchanged

## 6. Integration checks

- [ ] 6.1 Run the sample song and the two-guitar song with the final defaults; verify accuracy is not lower than the first report and update the limits in the README
