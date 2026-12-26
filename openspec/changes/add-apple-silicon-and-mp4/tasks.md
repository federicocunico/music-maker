# Tasks

Groups 1 and 2 are useful alone, on every system. The Mac needs 2 to 6; group 7 tries everything on the real song.

## 1. MP4

- [x] 1.1 Accept `.mp4` in `AUDIO_SUFFIXES` (`project.py`, `web/src/contract.ts`) and in the formats and file dialog of the home page; add `*.mp4` to `.gitignore`. Verify with `test_contract.py` and `SongsPage.test.ts`, updated to the new list
- [x] 1.2 In `import_song`, keep only the first audio track of an MP4, copied without encoding into `original.m4a`. Verify with tests that make small videos with ffmpeg: same decoded samples as the source, source unchanged, no video track in the project, same project when imported twice, title from the file name
- [x] 1.3 Refuse an MP4 without sound, or damaged, with the reason and no folder left behind. Verify with a test for each, in the terminal's import and through `POST /api/songs`
- [x] 1.4 Name MP4 in the README (quickstart, terminal) and in the help of `music-maker run`. Verify that `tutorial_files_chitarra_Learn_To_Fly_GUIT_2.mp4` is imported, lasts 4:06 and keeps an original of about 4 MB

## 2. ffmpeg with the project

- [x] 2.1 Add the table of releases (address, checksum, names inside) and the download into `tools/ffmpeg/`: checked before unpacking, only the expected names, executable, complete or absent. Verify with tests on a local server: right file, wrong checksum, interrupted download, already there, unknown system
- [x] 2.2 Put `tools/ffmpeg/` first in `PATH` when it is complete, for the program and what it starts. Verify with a test that `shutil.which` finds it before another one, that `yt-dlp` gets it, and that without the folder nothing changes
- [x] 2.3 Add `music-maker ffmpeg` and run it in `make setup`; ignore `/tools/` in git. When the download fails, say so and go on. Verify that `make setup` run twice downloads once, and that the container and the Windows program do not call it
- [x] 2.4 Compare the published checksums for Linux with the files, and the one for Windows with `packaging/launch.ps1`. Verify with a test that the two places for Windows agree
- [x] 2.5 Make `doctor` say which ffmpeg is used and name `make setup` first among the fixes. Remove ffmpeg from what the README asks to install, and add its licence and source to the terms. Verify with `test_doctor.py`

## 3. Install and start on a Mac

- [x] 3.1 Add macOS on Apple silicon to `pyproject.toml` and `uv.lock`, with its own pinned `torch`, `torchaudio` and `torchvision`. Verify that `uv sync --locked` works on the Mac, and that the entries for Windows and Linux in `uv.lock` are unchanged in the diff
- [x] 3.2 Read memory and processor of a Mac in `studio/computer.py`. Verify that the 43 tests that stop on `/proc` pass, and that `make test` passes on the Mac
- [x] 3.3 Teach `doctor` the Mac: chip and memory of its GPU, 8 GB asked, fixes that exist on a Mac. Verify with tests for each check, and that no message on a Mac names NVIDIA, a driver or `winget`
- [x] 3.4 Write the Mac into the README: what is needed, that Docker on a Mac has no GPU, closing other programs, `caffeinate` for long runs. Verify by following it from a fresh clone, with ffmpeg of Homebrew hidden from `PATH`, up to the open studio

## 4. The models on Metal

- [x] 4.1 Make `device()` answer `mps`, with `MUSIC_MAKER_DEVICE=cpu` to refuse it; add `light_device()` for Beat This!, ADTOF and the simpler models; keep `audio-separator` off the GPU when the processor was asked for. Verify with tests for the three devices, and one that loads no model on the GPU when it is refused
- [x] 4.2 Empty the cache of Metal in `free_gpu()`, set the limit of its memory, and explain its error in the studio and in the terminal. Verify with a test of the message, and on the Mac with a very low limit: the run stops, names the remedies, and continues from the same step
- [x] 4.3 Load MuScriptor on Metal one tensor at a time in `float16`, with the preparation of the sound in 32 bits. Verify with tests on a tiny model that every tensor of the file is used, that a missing or extra one is refused, and that the private functions of the library exist. NVIDIA and the processor keep the present way
- [x] 4.4 With medium (terms accepted by the user on Hugging Face), compare the notes of 30 seconds on Metal in 16 bits and on the processor in 32. Verify that at least 95% of the notes are the same within 50 ms; otherwise try `bfloat16` before going on. Write the result in `docs/evaluation.md`
- [x] 4.5 Run each separation model and the lead and rhythm split on Metal, on 20 seconds of the song. Verify that no stem is empty where it should sound, that none has invalid values, and note time and peak memory of each

## 5. Less memory while separating

- [x] 5.1 Write each instrument in `stages/separate.py` as soon as it is no longer needed, and drop it. Verify with a test that uses fake models and counts the arrays alive, and one that compares every file and `stems.json` with those of the previous code
- [x] 5.2 Verify that `test_fingerprints.py` passes with `fingerprints.json` untouched, and that a finished song of the workspace reuses every step

## 6. The lighter model, and what a run costs

- [x] 6.1 Add the choice `lighter` and the engine `muscriptor-medium` to `settings.py`, `song.py` and `stages/transcribe.py`, for both modes and for bars transcribed again. Verify with tests: off by default, saved with the song, separation reused when it changes, all passes made in quality mode, refused together with the simpler models
- [x] 6.2 Add medium to `registry.py`, pinned and checked, with its page and the sign-in command when access is missing; `music-maker models --lighter` downloads it. Verify with tests that without access the run stops before transcribing and no other model is used
- [x] 6.3 Add `--lighter` to the terminal and the checkbox to the home page, with what it costs and that its accuracy was not measured. Verify with `test_cli.py`, `SongsPage.test.ts` and the contract examples written again
- [x] 6.4 Add the times for `mps` and for medium to `timing.py`, and say before a run on a Mac what it will take and the quicker choices, in terminal and home page. Verify with tests for each device, and that the page on a Mac does not speak of the CPU
- [x] 6.5 Add `suggest.py` and its answer to `/api/computer`; show it beside the choice on the home page, on the processing screen with the model in use, and in the terminal before a run. Verify with tests: large on 8 GB of a Mac, medium on a small card, the simpler models below that, nothing when memory is unknown, and that no choice changes by itself
- [x] 6.6 Describe the lighter model in the README: memory, time, terms, sign-in. Verify that each command in it runs as written

## 7. The real song on 8 GB

- [x] 7.1 Write a script that runs a song on a Mac and reports the time, the most memory held and the most swap used for each step. Verify it on 30 seconds of the song
- [x] 7.2 Run `tutorial_files_chitarra_Learn_To_Fly_GUIT_2.mp4` whole, in fast mode, with medium and then with large. Done with other programs open, which is harder. Verify that both reach an exported `.gp`, that the run never holds more than 6 GB, and that the tab opens in the studio in time with the recording
- [x] 7.3 Run it in quality mode with large, the default. Verify the same as above; if it goes over 6 GB, find the step and lower it before going on
- [x] 7.4 Put the measured times into `timing.py`, and times, memory and the comparison of medium with large into `docs/evaluation.md` and the README. Verify that the time announced for the song is within 25% of the one it took
- [ ] 7.5 Verify that `make test`, `make test-browser` and `make lint` pass on the Mac, and `make test` on Windows or Linux with an NVIDIA card. If no such computer is at hand, say so in `docs/evaluation.md` instead of marking this done
