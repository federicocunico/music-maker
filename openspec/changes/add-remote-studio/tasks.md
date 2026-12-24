# Tasks

## 1. The queue

- [ ] 1.1 `Stage.gpu`; `studio/queue.py` in place of `jobs.py`: next start, rules, places, processor-only runs, pause, stop. Tests on the order and on every scenario of `gpu-queue` that needs no server
- [ ] 1.2 Bars transcribed again in the worker, for the studio at once and for the server in the queue; the page follows it without holding a thread, shows why it waits, and gives up its place when it is left. Test: the server process never loads PyTorch
- [ ] 1.3 Memory: the worker reports what it holds and its peak; `nvidia-smi` read; room worked out; start anyway. Tests with a stand-in card
- [ ] 1.4 The queue and the time each user used on the disk, taken up again at the start. Test: stop with one running and two waiting, start again

## 2. Times

- [ ] 2.1 The estimator, with the values measured for the project; the terminal and the studio use it. Tests for each scenario of `time-estimates`
- [ ] 2.2 The queue played forward with the function that decides what starts; start and ready times in the song's state and on its page. Tests: limit 1 and 2, question ahead, memory taken
- [ ] 2.3 Estimate and real time of every run kept
- [ ] 2.4 One run and two runs at once measured on the graphics card, time and highest memory; the numbers in `docs/evaluation.md` and the starting values in the code. (One run is measured. Two did not fit beside the 4 GB of other programs: to be done with the card free)

## 3. Accounts and doors

- [ ] 3.1 `accounts.py`: names, passwords, sessions, invitations, failed attempts. Tests with a clock under control, and with many threads at once: no failed write, an invitation used once
- [ ] 3.2 Two doors, `viewer`, the guard closed by default, headers, limits on what is sent; the app split into song, account and admin routes. Test over every route: no session, another user's session, another website, the local door reached under another name or through a tunnel
- [ ] 3.3 A library per user; live updates only about one's own songs; messages without folders at the remote door. Test: no answer to a user holds another user's name or title
- [ ] 3.4 Recordings read only as the supported formats and up to 20 minutes, Guitar Pro files with a limit. Tests with a playlist named as a song, ten hours in a small file, and a file that unpacks to too much
- [ ] 3.5 `music-maker server`, `server-password`, `funnel on` and `off`; refusal to start without a password or beside another studio. Test with the two real servers: the queue is taken up once, Ctrl+C stops both, a port that is taken stops the start
- [ ] 3.6 The server's own work counted per user and in all, with time limits. Test: many requests at once from one user, and the local door still answers

## 4. The admin's side

- [ ] 4.1 Disk, card, memory and processor; space per user and its limits
- [ ] 4.2 Admin routes: users, songs, queue, run details, accuracy, address, log. Tests for each scenario of `server-admin`

## 5. Sound

- [ ] 5.1 Compressed recordings made, kept and served; the player decodes them and falls back. Tests: size, and time offset below 5 ms in Chrome

## 6. Pages

- [ ] 6.1 Sign-in, invitation and account, from the design skill
- [ ] 6.2 Admin page
- [ ] 6.3 Songs and song pages: start and ready times, what a song waits for, notification, exported files as links
- [ ] 6.4 Browser tests: a colleague is invited, signs in, makes a tab and downloads it; the admin sees and stops it; nothing breaks the content security policy

## 7. Running it

- [ ] 7.1 Makefile and compose: `server`, `server-password`, `docker-server`, `funnel-on`, `funnel-off`; both ports only on this computer; the container starts again by itself, has a memory limit, no added rights and no Hugging Face token
- [ ] 7.2 README: how to go online, what colleagues do, what is free and its limits, how to go offline
- [ ] 7.3 `make studio` unchanged: its tests pass as they were

## 8. Verification

- [ ] 8.1 All tests, lint, types, build and browser tests, on this computer and in the container
- [ ] 8.2 Security review by an independent reviewer, who tries the running server from outside its doors; findings fixed
- [ ] 8.3 Independent review of the queue, the times and the pages; findings fixed
- [ ] 8.4 One real song through the server, start to download, with the expected times beside the real ones
- [ ] 8.5 The owner installs Tailscale, goes online, and a colleague makes a tab from elsewhere
