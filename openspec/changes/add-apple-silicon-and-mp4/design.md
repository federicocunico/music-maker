# Design

## Context

See proposal.md for the motivation. What shapes the approach:

- `registry.device()` knows `cuda` and `cpu`. On a Mac it says `cpu`, but `audio-separator` picks Metal by itself, so today a song would be separated on the GPU and transcribed on the processor.
- Each pass of MuScriptor builds the model in 32 bits on the device (5.5 GB), reads the whole file into memory (5.5 GB), copies it over and only then converts it.
- `stages/separate.py` keeps every instrument in memory until the end: 15 arrays of 87 MB for the song to try, 1.3 GB.
- On a Mac processor and GPU share the same 8 GB, and Metal lends at most 5.3 GB of them before the system suffers. PyTorch's own limit is higher than that, so a run that is too big fills the swap instead of failing.

### Tried on 26 December 2026, on the M2 with 8 GB, in a copy outside the repository

| Question | Answer |
|---|---|
| Do the packages install? | Yes, with a third environment and PyTorch 2.16.0, torchaudio 2.11.1, torchvision 0.29.2. With 2.11.0 there is no solution: `audio-separator` asks for 2.13 or newer on Apple silicon. The entries of Windows and Linux in `uv.lock` stay the same |
| Do the tests pass? | 555 pass, 12 are skipped. 2 fail and 41 stop at the start, all because `studio/computer.py` reads `/proc/stat` and `/proc/meminfo` |
| Does separation work on Metal? | Yes. The first of the four models took 49 s for 20 s of the song, loading included, with a peak of 3.4 GB on the GPU. 0.8 GB stayed taken afterwards, because `free_gpu` knows only CUDA |
| Does MuScriptor large fit? | Built straight in 16 bits: 2.6 GB of weights, 4.0 GB on the GPU while generating, 4.6 GB for the process, 15 tokens a second |
| And medium? | 0.6 GB of weights, 1.2 GB for the process, 75 tokens a second |
| Does the MP4 decode? | Yes, with the options the import uses now; only the extension is refused. Its AAC track copied into an M4A takes 3.9 MB instead of 28.7, and decodes to the same samples |
| Does the limit of Metal work? | Yes: above it PyTorch raises `RuntimeError: MPS backend out of memory` |
| Can separation be kept off the GPU? | Yes, by setting the device of the `Separator` before it loads the model |

MuScriptor was tried with its real architecture and random weights, because its weights need the user to accept their terms. Memory and speed do not depend on the values; the notes do, so nothing was known about the notes on Metal before task 4.4. The swap grew from 1.9 to 4.7 GB during these trials, with other programs open.

**Expected time for the song of 4:06**, an estimate from these figures and about 500 tokens for every five seconds: half an hour for a pass with large and six minutes with medium, plus about half an hour for the separation. So one hour (fast) to two and a half (quality) with large, and between 40 minutes and one hour with medium.

**Measured in group 7:** 23 minutes (fast) and 50 (quality) with large, 15 (fast) with medium. The separation takes 12 minutes, a pass with large 8 to 11, one with medium 2 and a half. The estimate was more than twice too long.

## Goals / Non-Goals

**Goals:**
- The same models, passes and steps on every system; only where and how they are loaded changes.
- No change in what Windows, Linux and the container compute.

**Non-Goals:**
- The same notes, digit by digit, on Metal and on NVIDIA. Half precision differs, and each five seconds continue from the notes before them.
- The server's queue looking at the memory of a Mac. It has no `nvidia-smi`, so runs start one at a time without waiting for memory, as on a computer without a card.
- Loading the main model differently on NVIDIA or on the processor.

## Decisions

### Three devices, and the small models on the processor

`device()` answers `cuda`, `mps` or `cpu`. `MUSIC_MAKER_DEVICE=cpu` forces the processor on a Mac, where `CUDA_VISIBLE_DEVICES` means nothing; `separator.py` then also takes the GPU away from `audio-separator`.

| Model | On a Mac | Why |
|---|---|---|
| MuScriptor, the four separation models, lead and rhythm | Metal | They take nearly all the time |
| Beat This!, ADTOF, the simpler models | Processor | A few seconds a song. ADTOF accepts only `cuda` and `cpu`, and memory on the GPU is better left to the others |

A function `light_device()` answers for the second row, so that the choice is written once.

*Alternative:* leaving each library to choose. That is what happens today, and nobody can then say what a run will take.

### The main model, one tensor at a time

On `mps` only, `Transcriber` builds the network on PyTorch's `meta` device, which takes no memory, and then reads each tensor from the file, converts it to 16 bits and puts it on the GPU. The file is mapped, so its pages can be dropped at any time. The part that prepares the sound stays in 32 bits, as in the library.

- **`float16`**, not the `bfloat16` used on NVIDIA: it is what the authors chose for Metal.
- The library offers no way to do this, so the code uses four of its private functions. `muscriptor` is pinned to 0.4.0, and a test fails if one of them disappears or if a tensor of the file is left out.

*Alternatives:* a copy of the file already in 16 bits reads less, but takes 2.7 GB of disk and has to be checked too. MLX may be faster, but means rewriting and validating the model. Both can come later if the measurements ask for it.

### Separated instruments are written as they come

`bass`, `guitar` and `piano` are written and dropped after the first model; `vocals`, `drums` and `other` stay only until the model that needs them has run. The arrays given to the next model are the ones in memory, never those read back from the 16-bit files, so results stay identical. `stems.json` keeps its order. This is about 1 GB less for a song of four minutes, on every system, and the version of the step does not change.

### Less memory while separating, on a Mac only

Found while running the whole song, which half a minute of it had not shown: the second model went over the limit of Metal, and the wind model held 6.8 GB. Three changes, none of which touches Windows, Linux or the processor:

- **The sums of the whole song stay out of Metal.** `audio-separator` keeps them beside the model when it thinks they fit. A variable it offers, `AUDIO_SEPARATOR_MPS_BUFFER_BUDGET_GIB`, puts them in ordinary memory. The model still runs on Metal.
- **The two RoFormers run in 16 bits**, with the option the library has for it and declares verified on Metal. On 20 seconds of the song each takes 1.9 GB less and 11 to 16% less time, and what changes in the sound is 57 to 74 dB below it (40 for the piano, which is silent there). The other two models are not on the library's list and stay in 32 bits.
- **The system is told not to keep large blocks that were freed** (`MallocLargeCache=0`), which lowers the peaks by about 1 GB more. macOS reads it only when a program starts, so the program starts itself again once, in `cli.main`. It is not in Apple's manual: where it is ignored, that memory is held again and nothing else changes.

*Alternatives:* cutting the song into pieces changes the results at the joints; a separate process for each model gives all its memory back, but is more to build and gains nothing over the third point. Fewer overlaps for the lead and backing vocals, which take half of the separation, would lower the accuracy without saying so.

### A limit for Metal

`free_gpu()` also empties the cache of Metal. When the device is `mps`, the limit is set to what the system recommends (`PYTORCH_MPS_HIGH_WATERMARK_RATIO=1.0`, and a lower one for the point where memory starts being reclaimed), unless the user has set it. `worker.explain` and the terminal recognise the error and name the remedies: close other programs, choose the lighter model.

### MuScriptor medium is a third engine

`settings.py` gets a choice `lighter`, off by default, and the engine `muscriptor-medium`. The steps that transcribe already depend on the engine, so changing it runs them again and nothing else, and songs already made keep their fingerprints. `every_pass` is true for both sizes.

- Terminal: `--lighter/--no-lighter`. Studio: a checkbox on the home page, on every system, next to the accuracy. It is not one of the choices that must be made.
- The file is pinned to revision `f32236969308476e01fd3aae67357de5feb05a2d` and SHA-256 `ac80adbdf85d87231735fd948af7013441c0afced316c4e9067fd5d8a7fb97ec`. It comes from Hugging Face only: the authors' copy on Google Drive is of large.
- Without access the run stops. Going on with large, or with the simpler models, would be a choice made in the user's place.
- `--lighter` and `--fallback` together are refused.

Large stays the default on 8 GB because it fits, and the project never lowers the accuracy by itself. How good medium is has never been measured here, and the texts say so.

### Which model to suggest

One function, `suggest.py`, takes the device, the memory of the computer and that of the graphics card, and gives the first of large, medium and the simpler models that fits, with the numbers it looked at. Accuracy decides, never time: the times are shown beside it. `/api/computer` carries the answer, so terminal, home page and processing screen say the same.

| Needed in all | NVIDIA: card / computer | Mac: what Metal may use / computer | Processor: computer |
|---|---|---|---|
| large | 6 / 8 GB, measured | 4.5 / 8 GB, measured | 12 GB, measured |
| medium | 4 / 8 GB, estimate | 3.5 / 8 GB, measured: separation takes 3.2, more than the model | 8 GB, estimate |

The total memory counts, not what is free at that moment: a suggestion that changes with every open window helps nobody, and programs can be closed. The two estimates for medium need an NVIDIA card, or a computer without one, to be measured.

### MP4: only its sound is kept

`.mp4` joins `AUDIO_SUFFIXES`. For it, `original` is made by copying the first audio track into `original.m4a` without encoding (MP4 container, so any sound an MP4 can hold fits). The song is still recognised by the checksum of the file the user gave. The formats and protocols ffmpeg may open stay restricted as they are.

*Alternative:* keeping the whole video. Nothing reads it, and it would count towards the space of each user.

### ffmpeg is always the project's own

`make setup` runs a new command, `music-maker ffmpeg`, which downloads a fixed release, compares its SHA-256, takes out only `ffmpeg` and `ffprobe`, and puts them in `tools/ffmpeg/`. The package puts that folder at the front of `PATH` for itself and the programs it starts, so no call changes and `yt-dlp` finds it too. If it is not there, the one of the computer is used.

| System | Release | Download |
|---|---|---|
| macOS, Apple silicon | 9.1, ffmpeg.martin-riedl.de, `macos/arm64/1795207104_9.1` | 28.6 + 28.5 MB, `1f66e9a690a7f1c9e60b012379f8869c11818d1797f45b21dbb2f2564ba61ae1` and `6ef2df5f575042923a28537ab37adf936f28bf3e7b85de23a1447ed447ec1dbd` |
| Linux, x86-64 | 9.1, same place, `linux/amd64/1795205506_9.1` | 33.6 + 33.5 MB, `707d4fa675932cc310e39e1506ac9224049786119689e345fed1c453a8a0896e` and `5e4c53c9c86d6371027efa83d62c2cea00e02ded0234d8cc952d06c9259e4b33` |
| Windows, x86-64 | 8.0.1, the one of the Windows program | 106 MB, checksum in `packaging/launch.ps1` |

The two files for the Mac were downloaded and looked at, not run: the checksums match, the Apple signature is valid, they need no other library, and they have the MP3 and Opus encoders the project uses. The two for Linux were downloaded too, and their checksums match.

*Alternative:* committing the files, which on Mac and Linux are small enough. They are GPL: passing them on in this public repository would oblige us to offer their source too, every update would stay in the history for good, and the one for Windows is above the 100 MB that GitHub accepts. A fixed, checked download gives the same result: the same ffmpeg for everyone, always. The PyPI packages have no `ffprobe`, which the import needs.

### Times on a Mac

`timing.py` has a table for `mps`, filled from the runs of task group 7. The simpler models were not measured on a Mac over a whole song. The lighter model has its own rate. As everywhere, the times learned on the computer then replace the table.

### Facts about the Mac

`computer.py` reads the processor's times from `host_statistics` and the memory from `vm_stat`, without a new dependency. `doctor` names the chip and the memory its GPU may use, asks for 8 GB, and every fix has words for a Mac.

## Risks / Trade-offs

- [Notes on Metal are worse than they should be] → Task 4.4 compares half a minute on Metal in 16 bits with the processor in 32, before anything else is built on it. It uses medium, because large in 32 bits does not fit in 8 GB; the code is the same for both. If 16 bits are the cause, `bfloat16` is tried, which takes the same memory. Large is then compared with medium and by ear.
- [8 GB are not enough with a browser open] → The terminal needs no browser; the README says to close other programs and names the lighter model. The limit of Metal turns a blocked computer into a message.
- [Separation goes over 6 GB on a long song] → It did, at 6.8 GB: see the decision above. Now a song of five minutes was separated in 5.4 GB, but two runs of the same song differed by 1 GB, so one may still go a little over. What grows with the song is ordinary memory, up to 0.5 GB for each minute more (the wind model), which the system can move to the disk: a song of eight minutes would hold more than 6.
- [A run of hours while the Mac sleeps] → The README names `caffeinate`. Finished steps are kept anyway.
- [An author removes the fixed release of ffmpeg] → The one of the computer is used, and setup says so. Updating means changing an address and a checksum in one place.
- [Different ffmpeg from before on Windows and Linux] → Songs already imported keep their decoded sound, so nothing runs again.
- [Two versions of PyTorch to maintain] → Unavoidable with this `audio-separator`. The tests run on both.

## Migration Plan

`make setup` after the update installs what is new. Nothing in `workspace/` or `models/` changes. Going back to the previous version works too, with one exception: it does not know the lighter model. Songs made with it keep their tab, but if they are transcribed again there, the simpler models are used without a word, because that version takes every engine it does not know for them.
