# Design

## Context

The program needs Python 3.12 with the locked packages, Node 22 and `exporter/node_modules` at run time, ffmpeg and ffprobe, the built pages in `web/dist`, and an NVIDIA GPU. Code finds `exporter/` and `web/dist` from the root of the repository (`config.REPO`), and the studio starts each run with `sys.executable -m music_maker.studio.worker`. Models go to `MUSIC_MAKER_MODELS` and the Hugging Face cache (`HF_HOME`), songs to `MUSIC_MAKER_WORKSPACE`; all three can already be moved with environment variables.

### Checked on 2026-12-21, without building or running anything

| Finding | Evidence |
|---|---|
| A container can be given the GPU by editing one Compose file on top of another | `docker compose config` on two trial files, not started |
| Compose has no optional GPU | The documentation describes only a mandatory reservation |
| make can detect the GPU without shell syntax | `$(shell docker info --format "{{json .DiscoveredDevices}}")` found `nvidia.com/gpu` with GNU Make 3.81 on Windows |
| The website check works behind a published port | It compares only the host name, so `127.0.0.1` and `localhost` pass on any port |
| The studio cannot listen outside the container yet | `HOST` in `serve.py` and the address in `vite.config.ts` are fixed to `127.0.0.1` |
| Signing in works without a browser in the container | `huggingface_hub` 2.8 signs in with a code entered on any device |
| Song folders are portable | No absolute path in the JSON files of the two songs in the workspace |
| Linux gets different packages from Windows | `diffq` 0.2.4 instead of `diffq-fixed`, source only, so it needs a compiler; `samplerate` bundles its library only for Windows and macOS, so Linux needs `libsamplerate0` |
| Download on Linux | 4.2 GB of packages, from the sizes in `uv.lock` and the PyTorch index |
| Models | 5.5 GB MuScriptor large, 1.6 GB separation and beats, 0.1 GB for each fallback model |
| Different ffmpeg | 8.0.1 on this computer, 7.1 in Debian trixie |
| Driver | CUDA 12.x needs 525 or newer on Linux and 527 on Windows (NVIDIA); here 610.88 |
| Clean Windows lacks a file | `c10.dll` of PyTorch needs `MSVCP140.dll`, which neither PyTorch nor the Python of uv contains |

### Not known until tried

- Whether the locked packages install and run on Linux at all. The README says so, but there is no record of it.
- Whether Docker Desktop lists `nvidia.com/gpu` on a computer without an NVIDIA GPU.
- Time on the CPU. `doctor` says "hours", which nobody measured. MuScriptor's own documentation says that `large` "really wants a GPU".
- Memory needed. A native run of a song of 4:05 reached 8.5 GB of working set while still running; Windows and Linux count differently.
- Speed of Windows folders from the container, final size of the image, and whether notes are identical.

### Found while building, 21 December 2026

| Finding | Measured |
|---|---|
| The locked packages install and run on Linux | All five imports work, `diffq` compiles; 199 Python tests and 230 page tests pass in the `dev` image |
| Size | 13.3 GB in Docker's list, 7.9 GB of it Python packages (more than the estimate of 9 to 12) |
| Build time | About 12 minutes the first time; 7 seconds after a change to the code. The packages are a layer of their own, linked, because a change below them wrote 8 GB again and took 5 minutes |
| Archives instead of git | On Linux every installed file is identical. On Windows only line endings differ, because git converted them |
| The port | `127.0.0.1` answers; the network address of the computer refuses the connection; other hosts and origins get 403 |
| Memory of a GPU run | 4.3 GB at most, without file cache. The 8.5 GB seen natively counted the model file mapped into memory. 8 GB for WSL2 are enough for the GPU |
| Notes differed at first | See "Same attention on both systems" |

### This computer

| | State |
|---|---|
| WSL | 2.6.3, kernel 6.6.87.2. Only the `docker-desktop` distribution |
| Docker | Desktop 4.103.0, engine 29.10.2, Compose 5.8.1, running. GPU visible to Docker as `nvidia.com/gpu=all`; not tried in a container |
| Memory for WSL2 | It was limited to 8 GB in `.wslconfig`; raised to 16 GB on 21 December 2026, in force after WSL restarts |
| Disk | About 30 GB free on C:, 282 GB on D:. Docker's data file takes 260 GiB on C:, but only 153 GiB are used inside it, so an image of 9 to 12 GB should fit without making it grow. The models take 7 GB more |

Nothing has to be installed. Docker reports 85 GB of unused images, but they belong to other projects, so this change never deletes them.

## Goals / Non-Goals

**Goals:**
- One lock file and one source tree for native, container and client.
- The container is finished and useful before work on the client starts.

**Non-Goals:**
- A smaller image for computers without a GPU. The CUDA packages also run on the CPU; one image means one thing to test.
- Bit-identical results between Windows and Linux as a promise. They are different builds of PyTorch and ffmpeg.

## Decisions

### Licences decide what may be packed

| Component | Terms found | Put in our installer or a public image? |
|---|---|---|
| MuScriptor weights | CC BY-NC 4.0, gated; the page asks the user to have the rights to the music they transcribe | No: each person must accept the terms |
| MuScriptor code | MIT | Allowed, not needed |
| ADTOF-pytorch, weights inside the package | No licence stated; converted from ADTOF, which is CC BY-NC-SA 4.0 | No |
| piano_transcription_inference (fork) | No licence stated | No |
| hf_midi_transcription and its weights | MIT | Allowed, not needed |
| Beat This!, code and weights | MIT | Allowed, not needed |
| `diffq`, `diffq-fixed` | CC BY-NC 4.0 | Avoid |
| audio-separator | MIT; asks to credit UVR | Allowed, not needed |
| BS-Roformer-SW, karaoke frazer/becruily, DrumSep | No licence found | No |
| 17_HP-Wind_Inst (UVR) | MIT with credit, according to audio-separator | Not packed, to treat all checkpoints alike |
| PyTorch with CUDA libraries | BSD; the NVIDIA agreement allows shipping cuBLAS, cuFFT and cuSOLVER with an application. cuDNN has its own terms, not checked | Avoid |
| ffmpeg builds of gyan.dev | GPL | Avoid, it would add source obligations |
| uv, Node, Python, alphaTab, its-mytabs code, fonts | MIT or Apache, MIT, PSF, MPL-2.0, MIT, OFL | Yes, with notices |

This is a reading of the published terms, not legal advice. Two consequences: the image is built by each developer and not published, and the client downloads from the original sources instead of carrying everything.

### Container: one image, two Compose files

The `Dockerfile` has four stages: pages (`node:22`), Python packages (compiler present, `uv sync --frozen --no-install-project` first so that code changes do not download PyTorch again), `runtime` (Python 3.12 slim on Debian trixie, ffmpeg, `libsamplerate0`, the Node program, no compiler) and `dev` (test and page tools). Base images are pinned by digest and uv by version. The process runs as user 1000, not root, with `init: true` so that a stopped run ends its worker.

`compose.yaml` works everywhere, on the CPU. `compose.gpu.yaml` adds only the NVIDIA reservation. The Makefile adds the second file when Docker reports `nvidia.com/gpu`; `GPU=0` or `GPU=1` overrides it. The look-up runs only for `docker-*` targets, so `make help` still needs no program. People without `make` get both commands in the README. A single file with two profiles was considered, but then a plain `docker compose up` starts nothing.

If detection is wrong, nothing is hidden: the program itself asks PyTorch which device it has and says when it is the CPU. The container cannot see a GPU it was not given, so there the message always adds what to do if the computer has one: `GPU=1`, and on Linux the NVIDIA Container Toolkit 1.18 or newer, which writes the description that Docker lists.

A Dev Container alone was rejected, because it ties the setup to one editor. Podman may work but is not tested.

Commands: `docker-setup` (build), `docker-login`, `docker-doctor`, `docker-models`, `docker-studio`, `docker-run`, `docker-auto`, `docker-dev`, `docker-test`. They mirror the native names, so the README table gets one more column.

### CPU: same accuracy, clear warning

Falling back concerns the device, never the engine. The default stays the most accurate mode with MuScriptor large, as the project already requires. Switching to `--fallback` automatically was rejected: it knows only guitar, bass, piano and drums, and the user would get a much poorer tab without having asked for it.

Before a run on the CPU, terminal and studio show the expected time and the two quicker choices (`MODE=fast`, one pass instead of four, and `--fallback`). The expected time comes from a measurement: task 3.1 times each step on the CPU, on one minute of music. Until then the documents say only "much slower, not measured", next to 21 to 25 minutes for a song of about 2:36 on the RTX 3090. The step times that the studio remembers are kept apart for GPU and CPU, because the two may share a workspace.

MuScriptor small is faster on the CPU, but the pipeline was never measured with it. Adding it is a separate change.

### Data

| Data | Place | Why |
|---|---|---|
| Models and sign-in | Named volume `music-maker-models`, mounted at `/models`, with `HF_HOME` and `MUSIC_MAKER_MODELS` inside | Large files read again in every pass; the Linux file system is faster and has no owner problems |
| Songs | `./workspace` of the checkout; `MM_WORKSPACE` moves them | The user's work stays visible in Explorer, is shared with the native installation, and cannot be deleted by removing volumes |
| Songs to import | `./data`, read-only | `make docker-run SONG="data/song.mp3"` uses the same path as natively. Files elsewhere are dropped on the studio |

Docker documents that Windows folders are slower. How much this matters is measured (task 2.6); if a run takes over 5% longer, the README recommends a checkout inside WSL or a volume for `MM_WORKSPACE`. `MM_MODELS` can point to a folder instead of the volume, for a full C: drive or to reuse models already downloaded.

On Linux the Makefile passes the user's id, so files belong to them. `workspace/` gets a committed `.gitkeep`, otherwise Docker creates the folder as root.

A song must not be processed natively and in the container at the same time; the README says so.

### Token

`make docker-login` runs `hf auth login`, which shows a code to enter in the browser and saves the token in the models volume. `HF_TOKEN` is passed on if it is set on the computer; it is then visible in `docker inspect`, so it is documented as the second choice. No build argument, `ENV` or copied file carries a token. `.dockerignore` lists what may enter the build and refuses the rest.

### Network

`--host` (and `MUSIC_MAKER_HOST`) lets the studio listen on all interfaces inside the container. Compose publishes the port only as `127.0.0.1:4310`. The checks on `Host`, `Origin` and `Sec-Fetch-Site` stay as they are. Docker before version 28 let computers on the same local network reach such ports, so the README asks for 28 or newer. The default for native runs stays `127.0.0.1`.

`MUSIC_MAKER_SHOWN_WORKSPACE` holds the folder outside the container, used only in messages. Fixes suggested by `doctor` differ in the container (`make docker-login` instead of `uv run hf auth login`).

### Development in the container

`docker compose watch` copies changed files into the container. Docker states that Linux containers get no change events for files on Windows drives; watch looks at the files on Windows instead, so live reload needs no polling. Each run starts a new process, so changed pipeline code is used by the next run, as natively. Browser tests stay native.

### Dependencies without git

`adtof-pytorch`, `hf-midi-transcription` and `piano-transcription-inference` move from git links to the GitHub archives of the same commits. This removes git from the image and is required for the client. The third one is brought in by the second, so it needs an override. GitHub does not promise that generated archives keep the same bytes; if a checksum ever changes, installing stops instead of using something else. This is done only if the installed files are identical to today's.

### Comparing results

`scripts/compare_workspaces.py A B` compares two workspaces step by step: checksums first, then notes by pitch and onset. It names the first step that differs. The decoded `mix.wav` is compared before anything else, because ffmpeg versions differ; if it differs, the comparison is repeated from a WAV, to separate the decoder from the models.

- Same notes: done, and documented.
- Different notes: `evaluate` on the 16 BabySlakh songs in both. The container is accepted if the written F1 differs by at most 0.005; the evaluation already treats a difference of 0.001 as noise. Otherwise the cause is found before the container is recommended.

### Same attention on both systems

The first container run separated the instruments identically, sample by sample, but MuScriptor gave different notes: of 4,800 notes of the mix 3,664 were the same, 500 moved, 636 were missing and 546 were new. PyTorch contains the "flash" attention only on Linux. Its last digits differ, and since each five seconds of music continue from the notes before them, small differences grow. With this variant switched off on the GPU, 40 seconds of music gave bit-identical notes in both, with and without a lineup, at the same speed. On Windows nothing changes. On the CPU the switch stays as it is, because both systems have the variant there and it is faster.

### Client: compared options

| Option | Prerequisites for the user | GPU | Size of our file | Main problem |
|---|---|---|---|---|
| **Installer with uv and the lock file (chosen)** | NVIDIA driver | Direct | Under 200 MB (estimate) | First start downloads about 10 GB (estimate) |
| Everything packed (portable folder) | NVIDIA driver | Direct | Several GB | Would redistribute components without a licence; GitHub accepts at most 2 GiB per file |
| PyInstaller | NVIDIA driver | Direct | Several GB | Same, and `sys.executable -m` and the folder layout stop working |
| Docker image with a launcher | Docker Desktop, WSL2 | Through WSL2 | About 10 GB (estimate) | Heavy for a person who does not develop; Docker Desktop is paid for larger companies |
| WSL distribution (`.wsl` file) | WSL 2.4.4, virtualization on | Through WSL2 | Several GB | One double click, but redistributes everything and needs WSL |
| Pinokio script | Pinokio | Direct | Tiny | Depends on another application |

The chosen installer contains uv, `node.exe`, the source, the lock file, the built pages and the exporter. The first start runs `uv sync --frozen --no-dev` into the program's own folders (Python, packages and cache), gets ffmpeg from a fixed release with a known checksum, then the models. The result is self-contained in its folder: nothing goes into `PATH`, and what the developers have is what the user gets.

The installer is made with Inno Setup, for the current user only, with a Start menu entry and an uninstaller. The program goes to `%LOCALAPPDATA%\Music Maker`, songs to `%USERPROFILE%\Music Maker`: they are large, so not in Documents, which is often synchronized online. If `MSVCP140.dll` or `VCRUNTIME140_1.dll` is missing, the installer runs Microsoft's redistributable, the only step that needs administrator rights. It looks for them in `{sysnative}`: the installer is a 32-bit program, and `{sys}` showed it the folder of the 32-bit files, where the second one never is.

The launcher checks the GPU with `nvidia-smi` before downloading anything. A console window then shows the progress and asks to accept the terms of the main model or leave it out; afterwards the studio opens. No account is needed: the authors of MuScriptor also share it openly, and that copy is used, with its checksum. A page for the first start would be nicer, but it needs a server before Python exists; it can come later.

A window that is open holds a named mutex. A second window opens the page, or says that the first is still preparing, instead of downloading the same files; the installer and the uninstaller ask to close it first, because Windows does not replace files in use.

Space is asked for once: what an earlier start downloaded counts, otherwise an interrupted start or an update would be refused for the space it already took. The main model, the largest file, goes on from where it stopped. Cards older than the installed PyTorch supports (before GTX 16 and RTX 20) are found by the driver but fail at the first calculation, so the launcher says so and uses the processor. It does the same without `nvidia-smi`: Windows Sandbox shows a part of the driver, which PyTorch finds and cannot use.

`packaging/components.json` lists every packed file with its licence and source. The build fails if a file is not in the list.

## Risks / Trade-offs

- [`diffq` does not build, or a package fails on Linux] -> It is the first task. `diffq` is only used by Demucs models, which this project does not load, but audio-separator requires it; try `diffq-fixed` on Linux too.
- [8 GB for WSL2 is too little: the run is killed] -> `doctor` compares the limit with the measured need and names `.wslconfig`. It never edits that file.
- [C: fills up] -> The README states the space needed, `doctor` checks it, and `MM_MODELS` can use another drive.
- [Wrong detection on a computer without a GPU] -> `GPU=0`, and a check on such a computer (task 3.4).
- [No computer without an NVIDIA GPU was available] -> On this one `GPU=0` was tried: `make docker-doctor` names the CPU and the time it takes, the studio opens, a run starts on the processor, and complete songs were made so on 21 December. Not proven: that `make` finds no card where there is none (it asks Docker), and cards of AMD or Intel, which count as none.
- [Windows warns about an unsigned installer] -> Explained in the README. Signing costs money and is left to the user. Where Smart App Control is on, unsigned programs are blocked and Microsoft offers no exception for one of them: the README says that the program cannot be used there.
- [An author removes a file that the client needs] -> The same problem exists natively. Checksums prevent silent replacement; the song keeps every finished step.
- [Two ways to install to maintain] -> Both use the same lock file, tests and README table.

## Migration Plan

Nothing to migrate: a native user keeps `uv` and the same folders. Changing the three git links is one commit that can be reverted alone. The container is removed with `docker compose down`; the models volume is deleted only on request.

## Open Questions

Each has a default, so work can start without an answer.

1. **Memory for WSL2 on this computer.** Decided: 16 GB. It affects every Docker project on the computer; task 2.3 still measures the real need.
2. **Space on C:.** Decided: the models go on D: with `MM_MODELS`. They can all be downloaded again. Docker's data stays where it is.
3. **Licence of this repository.** Default: none chosen, so the client is built and tried but not given to others (task 6.5 waits for it). The non-commercial parts are not included, but whoever uses the program must respect them.
4. **Signing the installer.** Default: unsigned.
5. **Publishing an image.** Default: no, for the licences above.
6. **Client on a computer without an NVIDIA GPU.** Default: explain and let the user continue on the CPU.
