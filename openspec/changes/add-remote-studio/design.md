# Design

## Context

The studio is one FastAPI app for one person: no accounts, one folder of songs, one queue in memory that runs one worker process at a time, and "transcribe these bars again" running on the graphics card inside the server itself, outside that queue. It answers `127.0.0.1` only. `one-state-of-a-song`, done first, made a song's state, choices and recordings known in one place each, and jobs known by their folder, which this change needs: two people may have songs with the same name.

The computer: Windows 11, one RTX 3090 (24 GB, of which other programs use part), Docker Desktop with WSL. A song of 4 minutes takes 25 to 35 minutes in the most accurate mode and 500 to 800 MB on the disk.

The people: one admin, who owns the computer, and a few colleagues who are trusted with the work but not with the computer. The internet is not trusted at all: a `ts.net` name is public from the moment its certificate is issued, and will be probed.

## Goals / Non-Goals

**Goals:** nothing changes for `make studio`; a stranger who finds the address gets a sign-in page and nothing else; a user cannot reach another user's songs or this computer's files; one queue for the graphics card that is fair and whose times can be believed; no money and no accounts elsewhere for the colleagues.

**Non-Goals:** protection from the admin, or from someone who can already use this computer; many servers, many graphics cards or many hundreds of users; codes from an authenticator app, which can be added to `accounts.py` alone later.

## Decisions

### Two servers around one app, and the door is not something a request can claim

`make server` starts two uvicorn servers in one event loop, on ports 4310 and 4320, both on `127.0.0.1` (in the container on all of its own addresses, published by compose to `127.0.0.1` alone). Each wraps the same app in a small `Door` that writes `scope["music_maker.remote"]`. The app reads that and nothing else: no header, host name or client address decides who is the admin. An app made for the server treats a request without a door as remote.

The door alone is one typing mistake away from the internet (`tailscale funnel 4310`), so the local door also keeps the check `make studio` has, that `Host` is this computer, and refuses any request with `X-Forwarded-For`, `X-Forwarded-Host`, `Forwarded` or `Tailscale-Funnel-Request`. Both listen on `127.0.0.1`; another address is accepted only inside the container.

Two uvicorn servers would each start and end the app, and the second would take Ctrl+C from the first: restoring the queue twice and stopping the workers while one door still answers. So both run with `lifespan="off"` and no signal handlers; `serve` enters the app's lifespan once, one handler stops both, and the queue closes after both have stopped. A port that is taken stops the start.

Alternatives: one port and a rule on the client's address, which is wrong as soon as anything forwards requests, and Funnel makes every request come from `127.0.0.1`; two processes, which would need to share the queue and the updates.

### Who is asking is decided in one place

A dependency `viewer(request)` gives `Viewer(name, admin, remote, library)`: the admin at the local door, or the session's user at the remote one, or 401. `open_song` looks inside `viewer.library` only, so a song of someone else is a 404 like one that does not exist. Admin routes live in a router whose dependency refuses everyone else. The guard is a middleware that refuses by default: at the remote door everything under `/api` needs a session except a short list of paths (`session`, `invitation`), so a route added later is closed until someone opens it. A test walks all routes of the app and checks each at the remote door without a session, and with another user's session.

`make studio` is the same app with no accounts: its viewer is always the admin, there are no admin routes, and `/api/me` says that this is not a server.

### Accounts: Python's own scrypt, sessions on the server

- Passwords: `hashlib.scrypt` with n=2^15, r=8, p=1, a salt of 16 bytes, `maxmem` 64 MiB, compared with `hmac.compare_digest`; at most two at a time, so that sign-ins cannot take the processor from the runs, and nobody guesses faster than about 7 a second. A name that does not exist costs the same hash.
- Sessions: 32 random bytes in a cookie `__Host-session` (HttpOnly, Secure, SameSite=Strict, Path=/); the server keeps only their SHA-256, with the user, when it was made and last used. Not a signed token: signing out, disabling and deleting must work at once.
- Invitations: 32 random bytes in the fragment of the address (`#/invite/...`), which browsers do not send, so that it is in no log; kept as a SHA-256 with the user and the time.
- Names are lowercased before any use, and match `[a-z0-9][a-z0-9-]{0,30}[a-z0-9]`: they are folders, and `Marta` and `marta` are one folder on Windows.
- An invitation is used up under the lock before the password is hashed, which takes a quarter of a second.
- Failures are counted by name and address, and by address alone. Funnel gives the address in `X-Forwarded-For`, which it writes itself; IPv6 counts by its first 64 bits. What is not locked is forgotten after a day, or when the table holds 10,000 entries; what is locked stays until its time. There is no limit on failures from everywhere together: a stranger could then lock everyone out with one attempt every two seconds.
- Changing requests also need `Origin` equal to the `Host` they were sent to, and `Sec-Fetch-Site` only `same-origin` or `none`, since another computer of the tailnet may count as the same site. Answers carry `nosniff`, no referrer, `no-store` for `/api`, and this content security policy: `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self' blob:; worker-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'` (alphaTab writes a `<style>` and plays from blob addresses). A browser test fails on any violation.

Alternatives: Tailscale's own identity, which needs every colleague in the tailnet (6 at most, and an app to install); a library for accounts, which brings a database and e-mail for one page of code.

### Everything the server keeps is in `workspace/.server`

`accounts.json`, `sessions.json`, `queue.json`, `settings.json` (places, address, space), `log.jsonl`, and `users/<name>/` with each user's songs as in a workspace of their own. A name with a dot is not listed as a song by the code that exists, so `make studio` does not see it. On Linux the folder is readable by its owner only. The admin's library is the workspace itself, so the admin's songs are the ones already there.

Each file is a `Kept` (`storage.py`): read once, then kept in memory, which is the truth, and changed and written whole under one lock. Reading and writing the files from many threads, as the stages do from one, fails on Windows with `PermissionError` (seen in a test). When a session was last used is written at most every 5 minutes.

One process at a time: the server holds an operating-system lock on `.server/lock`, which a crash releases, and which does not reach from the container to Windows, where the port that is taken says the same. The commands that change what the server keeps (`server-password`) refuse while it runs. `funnel on` runs on Windows, also when the server is in the container, so it gives the address to the running server through the local door.

### One queue, with rules given to it

`studio/queue.py` replaces `jobs.py` for both studio and server. A `Job` is a run or bars to transcribe again; both happen in the worker process, so the server never loads PyTorch and the card's memory is free as soon as a job ends. The queue asks a `Rules` object:

| | `make studio` | `make server` |
|---|---|---|
| places | 1 | 1 or 2, by the admin |
| bars again | at once, as today, but in a process of their own | take a place |
| memory | not looked at, as today | must be enough |
| kept on the disk | no | yes |

What a page asks for once, such as how long the bars to transcribe again are, is worked out when the job is made and kept with it: a song may change while its job waits, and one job that cannot be read must stop neither the pages nor the queue. What the queue only remembers, such as times and shares, may fail to be written, as on a full disk, without stopping it.

Which job starts now, if any, is one pure function, `next_start(waiting, busy, places, used, takes_place)`: a job that needs no place, or, while there is a place, the oldest job of the user who used the card least in the last 24 hours. The queue and the simulation for the expected times both call it, so what is promised and what happens cannot drift apart; what cannot be foretold, a pause and memory taken by other programs, the queue adds and the page says. Counting time and not starts is what makes it fair: four bars again take a minute, a song half an hour, and a song that stops at three questions would cost four turns.

Whether a job needs the card is read from the song's own plan: `Pipeline.ahead` gives the steps to do, and `Stage.gpu` says which use the card. A job with none starts at once and takes no place.

### Room on the card

`room = total - others - own`, from `nvidia-smi` every 5 seconds while something waits. `own` is, for each running job, the larger of what it needs and what it says it holds; `others` is what the card says is used, minus what our jobs say they hold. A run asks for its needs before it has taken them, so two runs cannot both see the same free memory. The needs are the highest peak of a run that transcribed, for that mode and models, plus a tenth, and 7 GB before the first one. The card is looked at again whenever a run ends, and a look during which one ended does not count. How many runs the forecast lets go together comes from the same sum. When nothing of ours runs and the need is more than the card has, the job starts anyway, and the admin can start any job that waits for memory. The first job in line is not overtaken by those behind it, which need as much. Measured: a run holds up to 5.2 GB, 6 with what the driver adds, so two at once fit on a card of 24 GB beside other programs that use up to 11; loading the model used to take 10.4 GB for a moment, until its file was read into the computer's memory instead of onto the card. Two together take 1.45 times as long each (`docs/evaluation.md`). `mem_limit` in the container, and the check itself, matter on Windows also because the driver silently moves what does not fit to the computer's memory, where a run is many times slower instead of failing.

### Expected times

`timing.py` becomes an estimator over a list of finished steps in `.times.json`, one file beside the admin's songs for everyone's: step, mode, models, device, length of the song, seconds, and whether another run shared the card. For each step the latest 30 are fitted with `a + b * length`, both at least 0; with fewer than three different lengths, or for steps never run, `a` is 0. Measured times of the old file are not carried over: they mixed models. In a run, the ratio between real and expected time of the finished transcription steps, weighted by their length and pulled towards 1 while little is known, multiplies those still to come, because their time follows the number of notes more than the length (in 24 excerpts r = 0.93 for the mix and the stems, 0.82 and 0.65 for the other two).

Everything the queue adds up is time alone on the card: what a step took beside another run is divided by the measured slowdown for the part they shared, before it corrects the next steps or is counted as its user's share. A step that only writes that there is nothing, as in the fast mode, corrects nothing.

The queue is then played forward: running jobs with what they have left, waiting jobs as `next_start` picks them, two at once as slow as measured. The time left on a song's page, the clock times and the bar of the whole run all come from that one forecast. Each run's estimate at its start is kept with its real time, and the admin page shows how many were within 15%. In the two real songs measured, today's estimate was off by 13% and 16%, and the first estimate on a computer by 21%; once learned, by 5% to 8% (`docs/evaluation.md`). The target of 9 in 10 is watched, not promised.

### Sound for remote listening

Opus at 128 kbit/s in WebM, made with ffmpeg the first time it is asked for and kept in `stages/listening`, so it goes with the intermediate results. The page asks for `/listen/<stem>` in place of `/audio/<stem>`, decodes with an `OfflineAudioContext` at 44.1 kHz and hands the player the same 16-bit samples as a WAV would. It asks for the WAV only if the browser cannot play this format or the server cannot make it: after any other failure ten times the bytes would fail too. The mix needs 1 MB per minute instead of 10.

### Removing what someone listens to

Windows removes no file that is being sent. Songs, intermediate results and users are therefore renamed first, which works on the whole folder or not at all: if something is in use the answer is 409, "try again in a moment", and nothing has changed. Only a user being deleted stays disabled meanwhile, and the answer says so: they could otherwise keep themselves from being deleted by listening on. Freeing the intermediate results takes away the tab that is generated from them, not the exported ones, which the song's page then offers, nor what someone is editing, which stays open and can be saved.

### Files from users are hostile

`ffmpeg` recognises formats by content: a playlist named `song.mp3` could make it read files of this computer or call addresses. Both `ffprobe` and `ffmpeg` get a list of allowed formats and only the `file` protocol. Bodies are counted as they arrive: 500 MB for a recording, 50 MB for a Guitar Pro file, 8 MB for what the pages write, 8 KB from someone not signed in. `ffprobe` says how long a recording is before it is decoded, and `ffmpeg` is told to stop there: ten hours of silence fit in 6 MB and unpack to 6 GB. Guitar Pro files are read with limits on the unpacked size. Links are only those of YouTube, as today. What is being received, and downloads that were prepared, are in temporary folders of the user's library, on the same disk as the song they become, and emptied at the server's start; a prepared download is gone after 15 minutes.

### The server's own work is counted

Runs are in the queue, but imports, prepared downloads, Guitar Pro files, compressed sound and waveforms are made by the server, in its 40 threads and its memory. One helper, `studio/turnstile.py`, lets at most 2 of them through at once for each user and 6 in all, without holding a thread while waiting; after 10 seconds, or 90 for sound, which a page asks for all together, the answer is 429. The local door does not count. `ffmpeg`, `ffprobe` and `node` get a time limit, and `node` a memory limit. An account has at most 6 pages listening for live updates; each checks its session at every heartbeat. Each user may have two requests to transcribe bars again open. The remote server answers at most 200 connections, and one on which nothing moves for 20 to 30 seconds is ended, whichever side is waiting. Someone not signed in is counted from the first byte sent to the last one read, 8 at a time for each address: 80 in all for the files of the pages, which can be read slowly, and 40 apart for signing in, so that neither keeps the other waiting. A sign-in must arrive whole within 5 seconds before it takes one of the few turns for checking passwords. The session is looked up for the pages too, so none of this touches who is signed in. Of uvicorn's two protocols the remote door uses the one that takes at most 64 KB of headers and no second request before the first is answered. Someone with a dozen addresses can still keep the sign-in page from others for as long as they go on; Tailscale is where they would be stopped.

### Pages

What the pages say about the server's rules, such as the length of a password, how long an invitation lasts, or how near an estimate must be, is generated from the server's code into `contract.ts`, like the names they share; a test fails when it is not what the code says. Whether a song is at work, or a user over the space, the server says and the pages do not work out again.

`/api/me` decides between the sign-in page and the studio. New pages: sign-in, invitation, account, admin; a menu with the name in the header. They follow the studio's existing design and start from the design skill. The admin page asks for the card, the memory and the queue every 3 seconds while it is open, and for the space, which means walking every folder, every minute. A song's page tells the clock times and, if allowed, sends a browser notification when a question comes or the tab is ready.

### The container

A service of its own in `compose.yaml`, which a plain `docker compose up` does not start. It works on files that others send, so it has no added rights, a memory limit, and no sign-in to Hugging Face: that is in a volume of its own, which only the studio's container gets. A main model that is not there yet comes from its authors' other copy.

### Going online

`music-maker funnel on` checks that Tailscale is there and signed in, runs `tailscale funnel --bg 4320`, reads the computer's name from `tailscale status --json`, saves it as the server's address and prints it. The address is never taken from a request, which could then decide where invitation links point.

## Risks / Trade-offs

- [The sign-in page is on the internet] → long passwords, few attempts, no route open by default, a test over every route, and an independent security review before the first use.
- [Funnel is in beta and its bandwidth limits are not published] → the remote door is an ordinary HTTP port: any other tunnel can point to it.
- [Two runs at once may be slower than one after the other] → one place by default. On this computer two did not fit beside the other programs, so how much they slow each other is not measured yet: the queue counts on twice as slow until it has seen it.
- [A local program can use the local door as the admin] → as with `make studio` today; it could as well read the files.
- [The computer restarts for updates] → the queue is on the disk; with the container, Docker starts the server again.
- [Tailscale's free plan is for non-commercial use] → said in the README.

## Migration Plan

Nothing to migrate: the first `make server` creates `.server`. Removing the feature is deleting that folder. `make studio` and the terminal work on the same songs before and after, but not while the server runs on them.
