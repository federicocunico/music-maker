# music-maker

Turns a recording into an editable, multi-track Guitar Pro tab, on your own computer. It separates the instruments, transcribes each one several times, keeps the notes that agree, and asks you about what it is unsure of. The exported `.gp` file contains the original recording, in sync with the tab.

Expect a good draft, not a finished score: some notes will be wrong or missing, and you will want to correct it in Guitar Pro.

## What you need

- Windows 10/11 or Linux, with an NVIDIA GPU. 12 GB of memory or more is recommended.
- About 20 GB of free disk space.
- [uv](https://docs.astral.sh/uv/getting-started/installation/), [Node.js 18+](https://nodejs.org), [ffmpeg](https://ffmpeg.org/download.html) and [git](https://git-scm.com/downloads). On Windows:

  ```
  winget install astral-sh.uv OpenJS.NodeJS.LTS Gyan.FFmpeg Git.Git
  ```

- Optional: `make` (`winget install GnuWin32.Make` on Windows). Every command below also has a version without it.

## Quickstart

**1. Install.** Open a terminal in this folder:

```
make setup
```

**2. Get access to the main model.** MuScriptor is free for non-commercial use, but you must accept its terms. Sign in to Hugging Face, accept them on the [model page](https://huggingface.co/MuScriptor/muscriptor-large), then run:

```
uv run hf auth login
```

You can skip this step. The program then uses simpler models that only know guitar, bass, piano and drums.

**3. Check your computer.** Every problem is listed with its fix:

```
make doctor
```

**4. Make a tab.** MP3, WAV, FLAC, OGG and M4A files work:

```
make run SONG="path/to/song.mp3"
```

The first run downloads the models (about 7 GB). The tab and a MIDI file are saved in `workspace/<song>/exports/`.

## Confirming the choices

The program stops three times. Press Enter to accept, or type a change:

| It asks about | Examples of changes |
| --- | --- |
| **lineup**: which instruments play | `+trumpet`, `-piano`, `winds=sax` |
| **rhythm**: tempo and bar lines | `half`, `double`, `bpm 98`, `meter 3`, `shift 1` |
| **parts**: who plays which notes, tunings | `answer 1 winds`, `move guitar winds 10-14`, `merge winds guitar`, `tuning bass bass-5-string` |

Each question names the audio files to listen to; they are in the song's folder in `workspace/`. `q` stops, and the next run continues from the same question.

You can change your mind after the export. Only the steps that depend on the choice run again:

```
uv run music-maker decide my-song parts "tuning bass bass-drop-d"
uv run music-maker run my-song
```

If you edited an exported file, the new export gets a different name and yours is kept.

## Commands

| With make | Without make | |
| --- | --- | --- |
| `make setup` | `uv sync` then `npm ci --prefix exporter` | Install |
| `make doctor` | `uv run music-maker doctor` | Check the computer |
| `make models` | `uv run music-maker models` | Download all models now |
| `make run SONG="a.mp3"` | `uv run music-maker run "a.mp3"` | Make a tab, with questions |
| `make auto SONG="a.mp3"` | `uv run music-maker run "a.mp3" --auto` | Make a tab without questions |
| `make status` | `uv run music-maker status` | List songs and progress |
| `make test` | `uv run pytest -q` | Run the tests |
| `make lint` | `uv run ruff check .` | Check the code style |
| `make clean` | `uv run music-maker clean` | Delete intermediate results, never songs or tabs |

Also useful:

- `make run` always uses the most accurate mode. `MODE=fast` (or `--mode fast`) transcribes once instead of four times, for a quick draft; the notes are not cross-checked.
- `uv run music-maker export my-song --no-audio` leaves the recording out of the file, for sharing the tab.

## Time

Measured on an RTX 3090 with a song of 2 minutes and 36 seconds:

| Mode | Time |
| --- | --- |
| quality (default) | about 19 minutes |
| fast | about 6 minutes |

Transcription takes most of it and grows with the length of the song. It used about 11 GB of GPU memory. Running again after changing the rhythm or the parts takes a few seconds; changing the lineup repeats most of the transcription.

## Limits

- Several guitars are written as one guitar part, and several wind instruments as one part unless you name them.
- Bends, slides, palm muting and other techniques are not detected.
- Strings and frets are a playable suggestion, not necessarily the ones used in the recording.
- The shortest notes are sixteenths and eighth-note triplets.
- Vocals, toms and cymbals are less reliable than the other parts.
- Expect mistakes. On four test songs with known notes, about two out of three written notes were right, and about two out of three real notes were found.
- Confidence says how well the models agree, not how likely a note is to be right.

## Terms

The models are downloaded from their authors and keep their own terms. MuScriptor's weights are for **non-commercial use only**, and some of the others do not state a licence, so use this project for personal and research purposes. Songs, results and models stay on your computer and out of git.
