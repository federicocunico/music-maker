# Proposal

## Why

The studio serves this computer only, so colleagues can make tabs only if they install everything themselves, and they need a GPU. This computer has one, and is always on. Letting a few trusted people use it from their own browser, safely, gives them the same results with nothing to install, and costs nothing.

Builds on `add-review-studio`, `add-transcription-pipeline` and `add-portable-installation`.

## What Changes

- `make studio` stays exactly as it is: this computer only, no sign-in, one person.
- A new `make server` (and `make docker-server`, the recommended way) runs the studio as a service with two doors on this computer: the local one, as today, used by the admin; and a remote one, which only Tailscale Funnel reaches, at a fixed `https://<computer>.<tailnet>.ts.net` address. Tailscale Funnel is free and needs no domain; colleagues need only a browser.
- Every request through the remote door needs a signed-in account. The studio keeps its own accounts: one admin, `admin`, whose password is typed in this computer's terminal the first time and stored only as a hash; the admin adds users, each of whom gets a single-use invitation link to choose their own password. Users' passwords have at least 12 characters. The admin's may be shorter, but then the admin can use only the local door, which needs no password, until it is made longer. Failed attempts lock the account for a while.
- Each user sees and changes only their own songs. The admin page lists everyone's songs.
- One queue for everything that uses the graphics card, also bars transcribed again. A run starts as soon as there is room: a free place (one at a time by default, at most two, set by the admin) and enough free graphics memory. The card is shared by the time each person used it in the last day: nobody waits for another person's second song, not even for the admin's. Work that does not need the graphics card does not wait. The queue survives a restart.
- Every waiting or running song shows when it starts and when it is ready. The times are learned from every finished step, as a fixed part plus a part that grows with the song, and the queue ahead is simulated. The admin page shows how often the estimate made at the start was within 15% of the real time.
- An admin page: disk space (free, per user, per song, intermediate results apart), the graphics card, memory and processor, the queue (stop a run, pause and resume, places), users (add, new link, disable, delete, space allowed), everyone's songs (free their intermediate results, delete), the accuracy of the estimates, and a log of sign-ins and changes.
- Through the remote door, sound for listening is sent compressed, and files are offered as downloads instead of folder names.

Out of scope: codes from an authenticator app, sign-in with Google or similar, more than one admin, people signing up by themselves, opening another user's song in the studio, e-mail notifications, Cloudflare and other tunnels, a server on a computer other than this one, and the Windows installer.

## Capabilities

### New Capabilities
- `remote-access`: the studio as a service with a local and a remote door, and what the remote door refuses.
- `user-accounts`: the admin, invited users, signing in and out, and each user's own songs.
- `gpu-queue`: one fair queue for the graphics card, with room checks and a limit set by the admin.
- `time-estimates`: when each song starts and is ready, learned from real runs, and how accurate that was.
- `server-admin`: the admin page for space, resources, the queue, users and the log.

### Modified Capabilities
- `stem-listening`: sound reaches remote listeners compressed.
- `extraction-control`: how many songs run at once is the admin's choice on the server, and one in the local studio.

## Impact

- Studio server: a second door, accounts and sessions, libraries per user, a new scheduler in place of the single-file queue, an estimator, admin endpoints, compressed sound.
- Pages: sign-in, invitation, the admin page, start and ready times, download links, a menu with the user's name.
- Terminal and Makefile: `server`, `server-password`, `docker-server`, `funnel-on`, `funnel-off`; compose publishes both doors to this computer only.
- Data: a hidden `.server` folder in the workspace with accounts, sessions, queue, settings, measured times and the log; users' songs inside it. Songs of `make studio` are the admin's songs.
- No new Python or npm dependency: password hashes use Python's `hashlib.scrypt`, and the graphics card is read with `nvidia-smi`.
- Tailscale must be installed and signed in on this computer, by its owner. Its free plan is for non-commercial use.
