# Tasks

Groups 1 to 4 give a complete container setup. Groups 5 and 6 are the client and can wait.

GPU runs, image builds and downloads need a computer that is not busy with another song. Check free disk space first; never delete Docker data of other projects.

## 1. Image

- [x] 1.1 Write the `Dockerfile` (`runtime` and `dev`) and `.dockerignore`, and build it from the current lock file; verify `music-maker --help`, `node --version`, `ffmpeg -version` and importing torch, audio_separator, muscriptor, adtof_pytorch and hf_midi_transcription in the container, and record the size and build time in design.md
- [x] 1.2 Replace the three git dependencies with archives of the same commits; verify that the installed files are identical on Windows and in the image, that `uv sync` works with git removed from `PATH`, and that the native tests pass. Keep the git links if the files differ
- [x] 1.3 Verify with a planted fake token, model and song in the build folder that neither the image files nor `docker history --no-trunc` contain them; add this as a script the developer can repeat
- [x] 1.4 Run the Python and page tests in the `dev` image; verify that they pass, or fix or skip with a reason each test that is tied to Windows

## 2. Compose, data and studio

- [x] 2.1 Add `--host` and `MUSIC_MAKER_HOST` to the studio, with `127.0.0.1` as default, and an address setting for the development server; verify with tests that the default is unchanged and that foreign `Host` and `Origin` headers are still refused when listening on all interfaces
- [x] 2.2 Write `compose.yaml` and `compose.gpu.yaml` with the volumes, the user id, `init` and the port on `127.0.0.1`; verify with `docker compose config`, and that the port refuses a connection to the computer's network address
- [x] 2.3 Process the sample song on the GPU in the container; verify that `doctor` names the GPU and the tab is exported, and record time, GPU memory and peak container memory next to a native run (24 December 2026: the figures are in docs/evaluation.md)
- [x] 2.4 Verify that models, sign-in and songs survive `docker compose down` and a rebuild, and that exported files can be deleted by the normal user on Windows and on Linux (Checked on 24 December 2026 with volumes of its own; for Linux, in a volume, as a user whose number is not the image's)
- [x] 2.5 Show folders outside the container in the studio, the terminal and `run.log` messages, and container fixes in `doctor`; verify with tests for both settings
- [x] 2.6 Measure the same song with the workspace in a Windows folder and in a volume; record both times and apply the 5% rule from the design to the README (24 December 2026: 3% longer in a Windows folder on the same SSD, so the README recommends nothing about the songs; a mechanical disk for the models costs much more, and it says so)
- [x] 2.7 Add the `docker-*` targets with GPU detection and `GPU=0/1`; verify in cmd, PowerShell and sh with GNU Make 3.81, that `make help` works without Docker, and that every target has an equivalent in the README

## 3. CPU

- [x] 3.1 Measure each step on the CPU on one minute of music, in quality, fast and fallback, with peak memory; record the table with the processor's name in `docs/`, and replace "hours" in `doctor` with what was measured
- [x] 3.2 Show the expected time and the quicker choices before a CPU run in the terminal and the studio, and keep remembered step times apart by device; verify with tests that mode and models do not change, and that automatic runs show the message without waiting for an answer
- [x] 3.3 Make `doctor` report a GPU that PyTorch cannot use, and memory below the measured need with the `.wslconfig` setting; verify with simulated values
- [x] 3.4 Start the container on a computer without an NVIDIA GPU, or record in design.md that none was available and what is therefore unproven; verify that detection picks the CPU and the studio opens. On this computer verify the same with `GPU=0` (No computer without an NVIDIA GPU was available: design.md says what stays unproven)

## 4. Same results, development and quickstart

- [x] 4.1 Write `scripts/compare_workspaces.py`; verify with tests for identical songs, one moved, one missing and one added note, and different audio
- [x] 4.2 Compare a native and a container run of the sample song, each from an empty workspace; record the result per step in `docs/evaluation.md`
- [x] 4.3 If notes differ, run the BabySlakh comparison in both and apply the rule in the design; record both tables. If they do not differ, note that this was not needed
- [x] 4.4 Add `docker-dev` with `compose watch`; verify on Windows that a changed page appears without a rebuild and that changed pipeline code is used by the next run
- [x] 4.5 Write the container quickstart in the README: driver, Docker 28 or newer, disk, memory, sign-in, first song, and that the image must not be published; verify by following it literally from a fresh clone with an empty models volume, and record the number of steps and minutes (24 December 2026, from a fresh clone and an empty models folder: `make docker-setup`, `make docker-studio`, the song dropped on the page; the tab after 38 minutes, 7 GB of models included)
- [x] 4.6 Verify the native installation on Windows from a fresh clone: `make setup`, `make doctor`, `make test`, and a finished song that is reused without recomputing (The suite and a song finished in the container: opened natively in 4 seconds, no step done again)

## 5. Client: program folder

- [x] 5.1 Write `packaging/build.py`, which collects uv, `node.exe`, source, lock file, pages and exporter into one folder, with `components.json` and the licence notices; verify that an unlisted file stops the build, and that the folder contains no model, ffmpeg, PyTorch or package without a licence
- [x] 5.2 Write the launcher: GPU and driver check, locked packages, ffmpeg with checksum, all inside the program's folders; verify with an empty `PATH` that it reaches the studio, that it continues after being interrupted, and that a changed file is refused (24 December 2026, also for a user name with a space, an accent and an apostrophe)
- [x] 5.3 Add the first start: terms of the main model, accepted or left out, models, then the studio, with a Start menu entry to accept later; verify both ways. (No sign-in: since its authors share the model openly too, accepting the terms is enough) (24 December 2026: accepted at the first start on this computer; left out, and accepted later from the Start menu, in Windows Sandbox, where the main model came in 174 seconds)
- [x] 5.4 Compare a song made by the client with a native one using `scripts/compare_workspaces.py`; verify identical notes, because both are the same Windows packages (Every step identical, on the RTX 3090)

## 6. Client: installer

- [x] 6.1 Write the Inno Setup script for the current user, with Start menu entries, the Microsoft runtime only when missing, and an uninstaller; verify that no administrator rights are asked when the runtime is present (24 December 2026, in Windows Sandbox: installed with the runtime when it was missing, and an update with the runtime there did not run it again. The first installer looked in the wrong folder and always did)
- [x] 6.2 Install on a clean Windows 11 without developer tools (a virtual machine or Windows Sandbox is enough to reach the studio; the GPU needs a real computer); verify each scenario of `client-distribution`, and record which ones ran on a GPU (24 December 2026, in Windows Sandbox without Python, Node, ffmpeg, git or Docker. On its processor: from the installer to the studio, an interrupted start, a damaged ffmpeg, the main model left out, and a song of 10 seconds with its two tabs in 5 minutes. On the RTX 3090 of this computer, not freshly installed: the same program folder, with the main model accepted. Not tried: Windows 10, and a real computer without NVIDIA)
- [x] 6.3 Verify an update over an older version and an uninstall: songs, edits, models and sign-in behave as in the spec (24 December 2026, in Windows Sandbox: an older version over which a newer one was installed kept the song, its tabs and the models, and started in 7 seconds; both are refused while the program is open; the uninstaller left only the songs. It ran silently, so its last message was not seen. There is no sign-in to keep)
- [x] 6.4 Document the client in the README for people who do not develop: requirements, size of the first download, the Windows warning, the terms of the models, where songs are; verify that someone who did not write it can follow it (24 December 2026: read twice by an agent that did not write it, as a newcomer; every step was clear. No person has followed it yet)
- [x] 6.5 Once the user has chosen a licence for the repository, add it and prepare the release file with its checksum; verify that `components.json` is complete. Publishing needs a separate go-ahead (25 December 2026: MIT, chosen by the owner, with the agreement of the other author. `components.json` is complete, and the build checks it. With the owner's go-ahead the installer is public as the pre-release 0.1.0, after the same file was installed, used and removed in Windows Sandbox)
