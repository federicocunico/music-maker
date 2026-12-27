# music-maker

Makes an editable, multi-track Guitar Pro tab on your own computer, in two ways:

- **GP from Sound** hears the notes in a recording.
- **GP from Sheet** reads them from a PDF of sheet music or of a tab: see [From a sheet](#from-a-sheet).

From a recording, it separates the instruments, transcribes each one several times, keeps the notes that agree, and asks you about what it is unsure of. The exported `.gp` file contains the original recording, in sync with the tab; a second one leaves the recording out.

Expect a good draft of a recording, not a finished score: some notes will be wrong or missing, and you will want to correct it in Guitar Pro.

## What you need

- Windows 10/11 or Linux, with an NVIDIA GPU: a GeForce GTX 16, RTX 20 or newer. 8 GB of memory or more is recommended: a song takes about 6. Or [a Mac](#on-a-mac) with Apple silicon and 8 GB of memory or more.
- About 20 GB of free disk space.
- [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js 22+](https://nodejs.org):

  ```
  winget install astral-sh.uv OpenJS.NodeJS.LTS      on Windows
  brew install uv node                               on a Mac
  ```

- Optional: `make` (`winget install GnuWin32.Make` on Windows; a Mac asks to install it the first time). Every command below also has a version without it.

[ffmpeg](https://ffmpeg.org), which reads the recordings, comes with the project: `make setup` downloads one fixed release into `tools/ffmpeg/`, checks it, and it is used before any other on the computer. Where there is no such release, as on Linux with an ARM processor, install it yourself.

If you prefer not to install these, use [Docker](#with-docker) instead: it brings all of them. Someone who only makes tabs and does not develop can use the [Windows program](#the-windows-program).

## Quickstart

**1. Install.** Open a terminal in this folder:

```
make setup
```

**2. Get access to the main model.** [MuScriptor](https://huggingface.co/MuScriptor/muscriptor-large) is free for non-commercial use, and you must have the rights to the music you transcribe. Sign in to Hugging Face, accept its terms on the [model page](https://huggingface.co/MuScriptor/muscriptor-large), then run:

```
uv run hf auth login
```

The model downloads by itself with the first song. Without the sign-in, it comes from the copy its authors share on Google Drive, and using it still means accepting their terms. Either way the files are checked before they are used.

To do without it, add `--fallback` to a run. The program then uses simpler models that only know guitar, bass, piano and drums.

**3. Check your computer.** Every problem is listed with its fix:

```
make doctor
```

**4. Make a tab.** Open the studio and drop a song on it. MP3, WAV, FLAC, OGG and M4A files work, and MP4 videos, of which only the sound is kept:

```
make studio
```

The first run downloads the models (about 7 GB).

A YouTube link works too: paste it in the field under the drop area. The link must be of one video (a video in a playlist counts, a playlist or a live stream does not) of at most 20 minutes. [yt-dlp](https://github.com/yt-dlp/yt-dlp), installed with the other packages, downloads the audio only. Downloading goes against YouTube's terms of service, so use it only for music you have the rights to. YouTube changes often: when downloads stop working, run `uv lock --upgrade-package yt-dlp && uv sync`. That applies to a source checkout only: with Docker, update `uv.lock` (`uv lock --upgrade-package yt-dlp`, or pull a newer version) and then run `make docker-setup`, and the Windows program needs a new release.

### The lighter model

The main model comes in two sizes. *Large* is the default. *Medium* knows the same instruments, takes about a quarter of the memory and of the time to transcribe, and may hear fewer notes right: nobody has measured that here. Choose it on the home page, under *Transcription model*, or with `--lighter` in the terminal; it is saved with the song, and `--no-lighter` goes back. It comes only from Hugging Face, so accept its terms on [its page](https://huggingface.co/MuScriptor/muscriptor-medium), which are those of the large one, and sign in with `uv run hf auth login`. It is another 1.2 GB; `uv run music-maker models --lighter` downloads it now.

The studio and the terminal say which model suits your computer: the most accurate one that fits in its memory and in that of its graphics card. It is only advice, and nothing is chosen for you. Changing the model of a song repeats its transcription, not its separation.

### Separate lead and rhythm guitar (experimental)

On the home page, under *Experimental features*, this splits the guitar track in two before the lineup, so that a solo is written as its own part instead of being mixed into the rhythm guitar. It is off unless you turn it on, and it is saved with the song.

- Lead and rhythm guitar are proposed only when each is heard for at least 10 seconds; otherwise there is one guitar, as usual. The lineup question lets you listen to both and remove the lead part; its notes then go to the rhythm part.
- The split only decides which part each note goes to. The notes are the ones found without it, and a pitch that both guitars play at once is written once.
- It has been tried on one song. Expect leakage, above all with other kinds of guitar sound.
- It takes two to three times the length of the song on a CPU with 12 cores, and downloads a 340 MB model the first time.
- The model is [listra92's](https://huggingface.co/listra92/MyModels) Mel-Band RoFormer. Its repository is tagged `openrail++` and gives no other licence text, nor what it was trained on.
- Turning it on or off for a song that is already done asks the lineup again, and what follows the lineup runs again, transcription included. Saved versions are kept.

### Add a harmony track (experimental)

Also under *Experimental features*, this adds a *Harmony* track after the other tracks of both tabs, with the name, diagram and fingering of each chord. When it is on, choose the shapes: *Jazz grips* (the default) or *Open and barre chords*. It is off unless you turn it on, and it is saved with the song. For a song already made, turning it on or off or changing the shapes runs only this step, which takes seconds, and saved versions are kept. The editor shows the tab without it, and an edited version you export gets its own chords. How the chords are found, and how often they are right, is under [The chords of a tab](#the-chords-of-a-tab-experimental).

## From a sheet

On the home page choose **GP from Sheet** and drop a PDF, or a PNG or JPEG. In the terminal:

```
make run SONG="path/to/sheet.pdf"
```

Several pictures are the pages of one sheet, in the order of their names. Drop them together, or run `uv run music-maker run "page 1.png" "page 2.png"`.

It needs no model to download, no sign-in, no graphics card and no ffmpeg. A PDF with strokes takes a few seconds, a picture about 5 to 10 seconds a page. No note is guessed by a model: the signs are compared with those of the usual music fonts, and fixed rules turn them into notes, so the same sheet always gives the same tab.

**What it reads.** A clean PDF exported from a notation program: standard notation, a tab, or both, one track or more, for guitar, bass, piano, drums and other instruments. To export one:

- **Guitar Pro**: *File*, *Export*, *PDF*. Show standard notation and tablature together if you can: the notation gives the lengths, the tab the strings and frets, and each checks the other.
- **MuseScore**: *File*, *Export*, format *PDF*.

**Pictures.** A PDF whose pages are pictures, a PNG or a JPEG is read too, also a cutting with a few lines of a sheet, and one long picture of many lines. A PDF with strokes is better when you can get one: what is printed is then known, not recognised. A picture must be a clean export too, with at least 8 pixels between two lines of a staff, better 14, which is 200 dots per inch in print. More than 300 dots per inch only takes longer. A smaller, tilted, shaded or pale one is refused, and so is light print on a dark background; the message says why. A small or blurred one is read, and you are told that signs may be missing: do not make a small picture larger, export it again. A staff that the edge of a cutting goes through is left out, and that is said. The words of a picture (title, tempo, tunings) are read by a small model that comes with the program. No model decides a note.

**What it does not read.** Scans, photographs and handwriting. Lyrics, chord names, fingerings and dynamics are left out.

**It stops once**, to show the tracks that it found: their names, instruments, tunings and the tempo. What is not printed is said, for instance *No tempo is printed, so 120 was taken*. Then it writes the tab, with bars, time changes, repeats, sections, voices and playing signs. There is one `.gp`, without audio, and a MIDI file.

**What it is unsure of is marked.** A bar that does not add up, a note where staff and tab disagree or a sign it does not know is a place to check. The Tab screen goes from one to the next and shows the same bar on the sheet above the tab.

A tab without stems or notation above it does not say how long the notes are. Their lengths are then estimated from the distance between the numbers, and every bar is marked.

## On a Mac

A Mac with Apple silicon (M1 or newer) runs everything on its own graphics, which share the memory of the computer. A song of 4 minutes and 6 seconds, on an M2 with 8 GB:

| Mode | Large model (default) | [Lighter model](#the-lighter-model) |
| --- | --- | --- |
| quality (default) | about 50 minutes | about 22 minutes, worked out from the fast mode |
| fast | about 23 minutes | about 15 minutes |

It held 5 to 6 GB while separating the instruments, whatever the model, and 4.6 while transcribing with the large one.

- **Close other programs first**, above all browsers and editors, on a Mac with 8 GB. A longer song needs more to separate: half a minute took 3.9 GB, four minutes 4.9 to 5.9, and five 5.4. What does not fit is moved to the disk, and the song takes longer. The program leaves the system a share of the memory: if the models need more, the song stops, says so, and goes on from the same step when you try again.
- **Keep it awake** during a long song: `caffeinate -i make studio`, with the lid open and the charger connected.
- `MUSIC_MAKER_DEVICE=cpu make studio` uses the processor instead of the graphics, which is slower.
- [Docker](#with-docker) on a Mac cannot reach the graphics, so it uses the processor. Install as above instead.
- Macs with an Intel processor are not supported.

## With Docker

The same program in a container, with the same songs folder. It uses the NVIDIA GPU when there is one and the CPU otherwise.

You need [Docker](https://docs.docker.com/get-started/get-docker/) 28 or newer and about 35 GB of free disk space. On Windows, use Docker Desktop with WSL2; for the GPU, a current NVIDIA driver on Windows is enough. On Linux, the GPU also needs the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).

```
make docker-setup
make docker-login
make docker-studio
```

The first command builds the container (about 4 GB of downloads). The second signs in to Hugging Face with a code; accept the terms of the [main model](https://huggingface.co/MuScriptor/muscriptor-large) first. Without the sign-in, the main model comes from its authors' copy on Google Drive. Then open http://127.0.0.1:4310 and drop a song on the page. The first song downloads the models (about 7 GB).

| With make | Without make | |
| --- | --- | --- |
| `make docker-setup` | `docker compose build` | Build, also after an update |
| `make docker-login` | `docker compose run --rm --entrypoint hf app auth login` | Sign in to Hugging Face |
| `make docker-doctor` | `docker compose run --rm app doctor` | Check the container: GPU, memory, models |
| `make docker-models` | `docker compose run --rm app models` | Download all models now |
| `make docker-studio` | `docker compose up` | Open the studio |
| `make docker-run SONG="data/a.mp3"` | `docker compose run --rm app run "data/a.mp3"` | Make a tab in the terminal; the song must be in `data/` |
| `make docker-auto SONG="data/a.mp3"` | `docker compose run --rm app run "data/a.mp3" --auto` | The same without questions |
| `make docker-dev` | `docker compose -f compose.yaml -f compose.dev.yaml up --build --watch` | Work on the project at http://127.0.0.1:4311; changed files are used at once |
| `make docker-test` | see the `Makefile` | Run the tests in the container |

`DOCKER=1` is another way to write the same: `make dev DOCKER=1` is `make docker-dev`. `make` looks for the GPU by itself; add `GPU=0` or `GPU=1` to decide. Without make, the GPU has to be asked for: put `-f compose.yaml -f compose.gpu.yaml` after `docker compose`.

Good to know:

- Songs and tabs are in `workspace/`, as without Docker. Do not work on one song in both at the same time.
- Models are in the Docker volume `music-maker-models` and the sign-in in `music-maker-signin`; `docker compose down` keeps them. To put the models elsewhere, write a file named `.env` in this folder, for example with `MM_MODELS=D:/music-maker-models`; choose an SSD, because on a mechanical disk a song can take almost twice as long. `MM_WORKSPACE` moves the songs and `MM_PORT` changes the port.
- WSL2 takes half of the computer's memory unless `.wslconfig` says otherwise. If it is too little, `make docker-doctor` says what to write there.
- Only this computer can open the studio. To let other people in, see [For other people](#for-other-people).
- Do not publish the image: some packages in it may not be redistributed.

## The Windows program

For someone who only wants to make tabs: one file to open, without a terminal, Docker or an administrator's password. Download `Music-Maker-Setup-….exe` from the [releases page](https://github.com/federicocunico/music-maker/releases); whoever develops the project makes it with `make installer`. It is a first version for trying: it was tested on Windows 11, with an RTX 3090 and with the processor alone, and not yet on Windows 10.

**What the computer needs.** Windows 10 (version 1809 or newer) or 11, 64 bit; about 20 GB of free space; an internet connection for the first start. An NVIDIA graphics card is strongly recommended, a GeForce GTX 16, RTX 20 or newer with 8 GB of memory and a driver of version 527 or newer: a song that takes 20 minutes with one takes hours without.

**1. Install.** Open the file. Windows may show a blue window, *Windows protected your PC*, because the file is not signed: choose *More info*, then *Run anyway*, only if the file comes from the releases page above. Where [Smart App Control](https://support.microsoft.com/windows/smart-app-control-faq-285ea03d-fa88-4d56-882e-6698afdb7003) is on, as on some new computers, Windows blocks every unsigned program without that choice, and this one cannot be used. If a component of Microsoft is missing, it is installed too, which takes some minutes, and Windows asks once for an administrator; on most computers it is there.

**2. Start it for the first time.** Leave *Start Music Maker* ticked on the installer's last page, or choose *Music Maker* in the Start menu. A black window opens. If it finds no graphics card that it can use, it says why: type `C` and Enter to go on without one. It downloads about 4 GB of packages, which takes some minutes, then waits for your answer about the main model:

- press Enter to accept [its terms](https://huggingface.co/MuScriptor/muscriptor-large): no commercial use, and only music you have the rights to. It is another 3 GB, 5 on the disk, needs no account, and knows every kind of instrument;
- or type `S` and Enter to leave it out. Simpler models are used, which know only guitar, bass, piano and drums. *Choose the main model* in the Start menu asks again whenever you like.

Then it downloads the models, 2 GB besides the main one, and opens the studio. All of it takes from ten minutes to an hour, depending on your connection. You can close the window at any moment: the next start goes on, and only the file it was downloading may start again.

**3. Make a tab.** The studio opens in the browser: drop a song on the page. The [next chapter](#the-studio) tells what each screen is for. Keep the black window open while you use it, and close it when you have finished. If you closed the page instead, choose *Music Maker* in the Start menu again.

Good to know:

- Your songs and tabs are in the folder `Music Maker` of your user, which *My songs* in the Start menu opens.
- To update, close the black window and open the newer installer. Songs, tabs, models and choices stay, and only what changed is downloaded.
- To remove it, close the black window and use *Uninstall Music Maker* in the Start menu. That frees the whole space except your songs, which stay where they are until you delete them.
- If the black window says that something went wrong, start Music Maker again: most problems are an interrupted connection, and finished files are kept.

## The studio

This is the way of a recording. [A sheet](#from-a-sheet) has three steps: **Reading**, **Tracks** and **Tab**.

![The tab screen: volumes of the recording and of the tab, the guitar tab with doubtful notes ringed, and one question about a note](docs/studio.png)

The studio runs in your browser and only on your computer. It takes a song through five steps:

1. **Lineup.** Listen to each separated instrument and correct the list.
2. **Rhythm.** Hear a click over the song. Move the bar lines, or halve or double the speed, until the click is right.
3. **Listen.** The song is transcribed. You can close the page; the work goes on. The separated instruments can be heard from any place, and **Download** takes them out as MP3: the ones you tick, mixed into one file (for instance everything but the guitar, to play along) or one file each in a zip. For a song with lead and rhythm guitar apart, the page and the download list those two instead of the whole guitar.
4. **Parts.** Hear the passages that could belong to two instruments, and choose who plays them.
5. **Tab.** Compare the tab with the recording, settle the doubtful notes, edit, and export.

On the tab screen:

- **Doubtful notes** have a dashed ring. **Next** goes through them: keep, remove, or give the note to another part. Below are the notes that were heard but left out; **Add** puts them in the tab.
- **Compare guitar only** plays the guitar of the recording together with the guitar of the tab. Use 50% speed and **Repeat** for difficult bars.
- **Edit** has every tool for notes, rhythm, effects, bars, parts and tunings. Click a string and type a number to write a fret; `?` lists all the keys.
- **Save a version** keeps your edits apart from the generated tab. Changing an earlier answer later never overwrites them.
- **Export** writes the `.gp` files and a MIDI file to `workspace/<song>/exports/`.

**Delete**, beside a song in the list, removes its recording and everything made from it, after asking. A song being processed has to be stopped first.

You can change the answer to any step later. The studio first tells you what has to be done again.

## For other people

The studio can also run as a server on this computer. Colleagues you invite open a web page, sign in, make tabs with your graphics card and download them. They install nothing, and see only their own songs. Everything else in this README stays as it is: `make studio` is still for you alone, on this computer.

**1. Start it.** The container is the better choice, because it works on files that other people send. It starts again by itself when Docker starts:

```
make docker-setup
make docker-models
make docker-server
```

The first start asks for the admin's password, which is kept only as a hash. Without Docker, `make server` does the same in this terminal until Ctrl+C. Then http://127.0.0.1:4310 is the studio with an *Admin* page, open to whoever uses this computer.

**2. Put it on the internet.** [Tailscale Funnel](https://tailscale.com/kb/1223/funnel) gives this computer a public `https` address, for free and without a domain or changes to the router. Install [Tailscale](https://tailscale.com/download) on this computer only, sign in, then:

```
make funnel-on
```

The first time it shows a page of Tailscale where you allow Funnel; allow it and run the command again. It prints the address, such as `https://my-pc.tail1234.ts.net`, which may take ten minutes to answer. `make funnel-off` takes the server off the internet; the studio goes on here.

**3. Invite people.** On the *Admin* page, write a name and send the link it gives you, privately: whoever opens it first chooses the password. It works once, for 48 hours. Someone who forgets the password gets a new link.

What to expect:

- **Queue.** One song at a time uses the graphics card. The next to start belongs to whoever used the card least in the last 24 hours, you included. A song also waits while other programs fill the card's memory. *Admin* can allow two songs at once, if there is room for the 6 GB that each takes. Each is then slower, but both are ready sooner than one after the other: 12 minutes instead of 17 for two songs of one minute. The queue is still there after a restart; a song that was running goes on from its last finished step.
- **Times.** Each song says when it starts and when it is ready. The times are learned from the songs done on this computer: expect the first ones to be off by 20%, the next by less than 10%. *Admin* shows how many were right within 15%.
- **Questions.** A song that stops to ask gives up its place, and is queued again when its owner answers. The browser can notify them while the page is open.
- **Space.** Each person has 20 GB, which you can change. A song of four minutes takes 500 to 800 MB, most of it intermediate results that *Admin* can free. With less than 5 GB left on the disk nothing new is accepted.
- **Admin from elsewhere.** The admin can sign in through the public address only with a password of at least 12 characters. A shorter one works on this computer alone.
- **Sleep.** The computer must stay on: turn off its sleep in the power settings.

What is free, and its limits: Tailscale's Personal plan is free for non-commercial use. Funnel is in beta, and its bandwidth limits are not published; recordings are heard compressed, so a song takes a few MB. The names of public addresses are listed openly, so strangers will find yours. They see a sign-in page and nothing else: there is no way to register, and wrong passwords are slowed down and then locked out for a while. Turn Funnel off when you do not need it.

You decide who may use the models and what they put in: [the terms](#terms) and the rights to the music apply to everyone you invite.

| With make | Without make | |
| --- | --- | --- |
| `make docker-server` | `docker compose run --rm server server-password --missing`, then `docker compose up --detach --wait server` | Start the server in a container |
| `make docker-server-stop` | `docker compose stop server` | Stop it |
| `make docker-server-password` | `docker compose run --rm server server-password` | Change the admin's password, with the server stopped |
| `make server` | `uv run music-maker server` | Start the server without Docker |
| `make server-password` | `uv run music-maker server-password` | Change the admin's password, with the server closed |
| `make funnel-on` | `uv run music-maker funnel on` | Put the server on the internet |
| `make funnel-off` | `uv run music-maker funnel off` | Take it off |

If you have only Docker, and not uv, run `tailscale funnel --bg 4320` yourself and write the address under *Address* on the *Admin* page. Always 4320, never 4310: 4310 is the admin's door, and refuses visitors from elsewhere. In `.env`, `MM_REMOTE_PORT` changes the port of the server for others and `MM_MEMORY` the memory the container may use (14 GB).

## In the terminal

Everything except listening and editing also works without the studio, on the same songs:

```
make run SONG="path/to/song.mp3"
```

An MP4 video works as well. A YouTube link can take the place of the file: `make run SONG="https://youtu.be/..."`. As [in the studio](#quickstart), it must be one video of at most 20 minutes, and downloading goes against YouTube's terms, so use it only for music you have the rights to. If downloads stop working, run `uv lock --upgrade-package yt-dlp && uv sync`.

The program stops three times. Press Enter to accept, or type a change:

| It asks about | Examples of changes |
| --- | --- |
| **lineup**: which instruments play | `+trumpet`, `-piano`, `winds=sax` |
| **rhythm**: tempo and bar lines | `half`, `double`, `bpm 98`, `meter 3`, `shift 1` |
| **parts**: who plays which notes, tunings | `answer 1 winds`, `move guitar winds 10-14`, `merge winds guitar`, `tuning bass bass-5-string` |

[A sheet](#from-a-sheet) takes the place of the file too: `make run SONG="path/to/sheet.pdf"`. Then the program stops once, for its **tracks**: `tempo 98`, `tuning t1 guitar-drop-d`, `capo t1 2`, `kind t2 piano`, `join t1 t2`, `split t1`, `remove t2`.

Each question names the audio files to listen to; they are in the song's folder in `workspace/`. `q` stops, and the next run continues from the same question.

You can change your mind after the export. Only the steps that depend on the choice run again:

```
uv run music-maker decide my-song parts "tuning bass bass-drop-d"
uv run music-maker run my-song
```

If you edited an exported file, the new export gets a different name and yours is kept.

### The chords of a tab (experimental)

A *Harmony* track can be added after the other tracks of a tab: one chord per bar, or up to four where the harmony moves, each with its name, diagram and fingering, and rests where the band stops. The chords are worked out by rules from the notes of the pitched tracks and, for a song made here, from its stems. The other tracks are left as they are.

For a song, ask for it when you make the tab. It is off unless you ask, and it is saved with the song, so later runs keep it:

```
uv run music-maker run "song.mp3" --harmony
uv run music-maker run my-song --voicing standard
uv run music-maker run my-song --no-harmony
```

Both published tabs then end with the track, and so does an edited version you export from the studio, with chords from its own notes. The studio's editor still shows the tab without it. For a song already made, turning it on or off or changing the shapes runs only this step, which takes seconds: nothing is asked again and saved versions are kept. `music-maker run` and `make run` always use the most accurate mode, so to keep a song made with `--mode fast` as it is, add `--mode fast` again.

For any Guitar Pro 7 or 8 file:

```
uv run music-maker harmony "song.gp"
uv run music-maker harmony "song.gp" --song my-song --voicing standard
```

It writes `song (harmony).gp` and prints the chart; `--output` names another file, `--replace` writes over the file itself, and a *Harmony* track already at the end is replaced. `--song` uses the stems and bars of a song of the workspace. Guitar Pro 6 and older files are refused and nothing is written.

`--voicing jazz`, the default, uses grips with the root on the sixth or fifth string and no open strings; `standard` uses open and barre chords and drops ninths and other colours. `src/music_maker/harmony.py` needs only NumPy, and librosa for the stems, so it can also be copied and used on its own: `python harmony.py "song.gp" [--stems DIR --grid grid.json]`.

On one song checked by hand it found the right root on 86% of the beats with the stems, 83% from the notes alone. Expect mistakes where the transcription is poor, in fills, and in music that does not follow common progressions.

## Commands

| With make | Without make | |
| --- | --- | --- |
| `make setup` | `uv sync`, `npm ci --prefix exporter`, `npm ci --prefix web`, `npm run build --prefix web`, `uv run music-maker ffmpeg` | Install |
| `make doctor` | `uv run music-maker doctor` | Check the computer |
| `make models` | `uv run music-maker models` | Download all models now |
| `make studio` | `uv run music-maker studio` | Open the studio |
| `make run SONG="a.mp3"` | `uv run music-maker run "a.mp3"` | Make a tab in the terminal, with questions |
| `make auto SONG="a.mp3"` | `uv run music-maker run "a.mp3" --auto` | Make a tab without questions |
| `make status` | `uv run music-maker status` | List songs and progress |
| `make evaluate` | `uv run music-maker evaluate` | Measure accuracy on songs with known notes |
| `make test` | `uv run pytest -q`, `npm test --prefix web` | Run the tests |
| `make test-browser` | `npm run build --prefix web`, `npm run e2e --prefix web` | Try the studio in Chrome, without the models |
| `make dev` | `uv run music-maker studio --dev` | Start everything here with live reload, to work on the project |
| `make installer` | `uv run python packaging/build.py --installer`, after `make setup` | Make the Windows installer in `installer/`; needs [Inno Setup](https://jrsoftware.org/isinfo.php) (`winget install JRSoftware.InnoSetup`) |
| `make lint` | `uv run ruff check .` | Check the code style |
| `make clean` | `uv run music-maker clean` | Delete intermediate results, never songs or tabs |

Also useful:

- `--lighter` transcribes with [the lighter model](#the-lighter-model).
- `make run` always uses the most accurate mode. `MODE=fast` (or `--mode fast`) transcribes once instead of four times, for a quick draft; the notes are not cross-checked.
- Every run writes two tabs: `my-song.gp` with the recording inside and `my-song (no audio).gp` without it, for sharing. `uv run music-maker export my-song` writes them again.

## Time

Measured on an RTX 3090 with a song of 2 minutes and 36 seconds:

| Mode | Time |
| --- | --- |
| quality (default) | about 21 minutes |
| fast | about 6 minutes |

Transcription takes most of it and grows with the length of the song. It uses about 6 GB of GPU memory. A song of 8 minutes and 20 seconds took 20 minutes in fast mode. Running again after changing the rhythm or the parts takes a few seconds; changing the lineup repeats most of the transcription.

## Measuring accuracy

To know whether a setting makes the tabs better, measure it on songs whose notes are known:

```
make evaluate DATASET=babyslakh
make evaluate DATASET=babyslakh COMPARE=quality,fast,lineup+stems,quality:enough=3
```

- **BabySlakh**: 20 synthesized songs with their MIDI. Download `babyslakh_16k.tar.gz` (883 MB) from [Zenodo](https://zenodo.org/records/4603870) and unpack it in `data/slakh`. A minute of each song is used; the four songs used to choose the default values are left out.
- **GuitarSet**: real acoustic guitar recordings. `uv run music-maker evaluate --dataset guitarset --download` fetches 700 MB once and keeps ten excerpts in `data/guitarset`.
- **Your songs**: in the studio, choose Edit, then *Notes known to be right…*, to keep bars you have checked; or import a correct tab of the song. In the terminal: `uv run music-maker reference my-song --bars 7-22 --tracks "Bass,Guitar"` or `--import tab.gp`. Then `make evaluate` measures every song that has some.

A note is right when its pitch is right and it starts within 50 ms of the real one. *Heard* measures the notes at the time the models heard them, *written* where the tab puts them, so you can tell transcription errors from rhythm errors. Notes an octave off are counted apart. `COMPARE` takes `quality`, `fast`, passes joined by `+` (`mix`, `lineup`, `shifted`, `stems`), and changes of the voting rule after a colon. The results so far are in [docs/evaluation.md](docs/evaluation.md).

## Limits

Of a sheet, see [From a sheet](#from-a-sheet). Of a recording:

- A second guitar is not found by itself: add it to the lineup. Its notes are divided from the first one's only when the two sit clearly apart between left and right, and on the real songs tried so far that was never clear enough. Otherwise all the notes stay in one part, and the Parts screen lets you move, swap or merge bars. Several wind instruments are one part unless you name them.
- Bends, slides, hammer-ons, pull-offs, vibrato and palm mutes are suggested in the Check panel and written only when you accept them. They were measured on synthetic strings, which are easier than real ones.
- Strings and frets are a playable suggestion, not necessarily the ones used in the recording. When a chord cannot be played by one hand, the notes that do not fit are left out, octaves first.
- The shortest notes are sixteenths and eighth-note triplets.
- Vocals, toms and cymbals are less reliable than the other parts.
- Expect mistakes. On songs with known notes, about three written notes in four were right. Four real notes in five were found when a guitar played alone, and three in five in full songs. About one right note in three was given to the wrong instrument. See [docs/evaluation.md](docs/evaluation.md).
- Confidence says how well the models agree, not how likely a note is to be right.

## Terms

The code of this project is open source, under the [MIT licence](LICENSE). That covers neither the models nor the packages it downloads.

The models are downloaded from their authors and keep their own terms. MuScriptor's weights are for **non-commercial use only**, and some of the others do not state a licence, so use this project for personal and research purposes. Songs, results and models stay on your computer and out of git. ffmpeg is downloaded from who builds it, [Martin Riedl](https://ffmpeg.martin-riedl.de) for Mac and Linux and [Gyan Doshi](https://www.gyan.dev/ffmpeg/builds/) for Windows, under the [GPL](https://www.gnu.org/licenses/gpl-3.0.html); its source is at [ffmpeg.org](https://ffmpeg.org/download.html), and it is not part of this repository. Sheets are read with [pdfplumber](https://github.com/jsvine/pdfplumber), under the MIT licence, and [pypdfium2](https://github.com/pypdfium2-team/pypdfium2), under Apache 2.0 or BSD 3-Clause. The words of a picture are read with the model in [RapidOCR](https://github.com/RapidAI/RapidOCR), under Apache 2.0, made by [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR), also under Apache 2.0. The shapes of the signs in `src/music_maker/sheet/symbols.json` and `picture/outlines.json` were drawn from the fonts Bravura, Gootville, Leipzig, Leland and Petaluma, under the [SIL Open Font License](src/music_maker/sheet/OFL.txt), and those of the figures of a tab from the fonts of Foxit in PDFium, DejaVu, Roboto and STIX, under [their own open licences](src/music_maker/sheet/picture/LETTERS.txt). The studio contains code from its-mytabs; see [web/THIRD_PARTY.md](web/THIRD_PARTY.md).
