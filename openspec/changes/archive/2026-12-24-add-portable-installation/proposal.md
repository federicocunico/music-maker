# Proposal

## Why

A new developer has to install uv, Node, ffmpeg, git and make by hand, and any version difference shows up later as a problem in the pipeline. Someone who only wants to make tabs has to do the same, and must know what a terminal is. Both should reach a first tab with very little to install, on the GPU.

Builds on `add-transcription-pipeline` and `add-review-studio`.

## What Changes

First part, useful alone:

- Run the whole project in a Docker container on Windows (WSL2) or Linux. Docker and the NVIDIA driver are the only things to install.
- Use the NVIDIA GPU when there is one, the CPU otherwise, without editing files. The accuracy does not change by itself: on the CPU the default stays the most accurate mode, and the user is told how long it takes and how to choose something quicker.
- Keep models, sign-in and songs outside the container.
- Add `make docker-*` commands, each with an equivalent for people without `make`.
- Check that the container writes the same notes as the native installation.

Second part:

- Offer a Windows version for people who only use the program: one small installer, no terminal, no Docker, no administrator rights except for one Microsoft component that is often already there. It uses the GPU directly and downloads its parts and the models from their authors the first time it starts.

The native installation keeps working as it does today.

Out of scope: publishing a prebuilt image, AMD and Intel GPUs, macOS, a client for Linux, automatic updates, and a version that installs without internet.

## Capabilities

### New Capabilities
- `container-setup`: building and running the project in a container, with its data kept outside.
- `compute-device`: choosing GPU or CPU, and telling the user what the choice means.
- `client-distribution`: an installable version for people who do not develop.

### Modified Capabilities

None. `project-tooling` belongs to the open change `add-transcription-pipeline`; its commands are not changed.

## Impact

- New `Dockerfile`, `.dockerignore`, `compose.yaml`, `compose.gpu.yaml`, a comparison script and a `packaging/` folder.
- Small additions to the studio (address to listen on, folder names shown to the user), the environment check, `web/vite.config.ts`, the Makefile and the README.
- Three Python dependencies change from git links to archives of the same commits, so installing no longer needs git.
- Nothing is redistributed whose terms do not allow it. The survey is in design.md: MuScriptor, ADTOF and `diffq` are non-commercial, and several checkpoints and two code packages state no licence.
- The repository itself has no licence. One is needed before the client is given to others.
