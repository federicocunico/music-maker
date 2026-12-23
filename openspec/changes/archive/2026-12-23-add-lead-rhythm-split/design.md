# Design

## Context

- A stage's fingerprint covers only the settings it names and the fingerprints of the stages it needs (`pipeline.py`).
- `lineup` adds one "Guitar" when the guitar stem is active. With two guitars, `parts` divides their notes by stereo position, which has not worked on real songs.
- The model is listra92's Mel-Band RoFormer (`misc/` in `listra92/MyModels` on Hugging Face). It predicts the lead; rhythm is the guitar track minus the lead.
- `audio-separator` runs only models in its own list, and its `MelBandRoformer` ignores `mlp_expansion_factor` for the mask layers, so this model does not load as it is.

## Goals / Non-Goals

**Goals:**
- Songs without the feature behave exactly as today.
- No start from the home page without both required choices.

**Non-Goals:**
- Transcribing the lead and rhythm tracks separately.
- A terminal option; clean against distorted guitar.

## Decisions

- **Accuracy and doubts start unselected**, and the function that starts a song refuses without them, so Enter in the link field cannot bypass the disabled button. What is missing is written beside the button and in the tooltip of its wrapper.
- **A stage of its own, `lead_rhythm`, present only for songs that have the feature on.** It is then also added to what `lineup` and `parts` need. Adding it for every song would change those fingerprints and process finished songs again.
- **Saved per song** in `settings.json`, next to the mode, and sent with the run request. A run that does not mention it keeps the saved value.
- **The split is used to share out notes, not to find them.** The transcription passes stay as they are, so no extra transcription time. A pitch both guitars play at once goes to one of them.
- **With the two tracks present, they replace the stereo rule** for dividing the two guitars.
- **The model is built with the library's classes and our own chunking**, with the config's expansion factor, pinned to one revision with the SHA-256 of both files in `models/lead_rhythm.py` (the lists in `models/registry.py` are for models `audio-separator` runs). It is loaded with `weights_only`, because it comes from a third party. Alternative: patch the installed library. Rejected: lost at the next install.
- **The file is fetched from its author's page and not redistributed.** The README states what is known about its licence.
- **The link is kept in `project.json`**, as it was pasted, once it has passed the YouTube check. Songs made before have none.
- **A deleted song's folder is renamed to a dot name before it is removed**, so it is never listed half removed. The studio finishes such removals when it starts.
- **A song's size is added up from its files** each time the list is read.

## Licence

Read on the model's repository, `listra92/MyModels`:

- The repository is tagged `openrail++` and nothing else: its README is empty, there is no licence text beside the files, and what the model was trained on is not stated.
- OpenRAIL++-M allows downloading and using a model, commercially too, except for the uses in its Attachment A. None of them is transcribing music. Its conditions on passing the model on do not arise, since the project downloads it from the author.

So the project may download and use it, on the strength of that tag alone.

## Risks / Trade-offs

- [Tried on one song only] → Experimental and off by default; tasks check two more kinds of song before it is offered.
- [Lead track leakage makes a false lead part] → Threshold on how long and how loud the lead is, set on the test songs; the user can remove the part.
- [The author removes or changes the file] → The checksum stops the run with a message; the feature can stay off.
- [Licence stated only by a tag] → Said in the README; the feature is off unless asked for.
