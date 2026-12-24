# server-admin Specification

## Purpose

Gives the admin one page to keep the server healthy: space on the disk, the state of the computer, the queue, the users and their songs, the accuracy of the estimates, and what happened.

## Requirements

### Requirement: Only the admin opens the admin page
The admin page and every admin action SHALL be available to the admin only, at either door.

#### Scenario: Other user
- **WHEN** a user who is not the admin asks for the admin page's data
- **THEN** the answer is 403

### Requirement: Disk space
The admin page SHALL show the space free and in all on the workspace's disk, the space of the models, and for each user the space their songs take, split into intermediate results and the rest.

#### Scenario: Per user
- **WHEN** Marta has two songs of 800 MB each, 600 MB of which are intermediate results
- **THEN** the page shows 1.6 GB for Marta, of which 1.2 GB are intermediate results

### Requirement: Space allowed per user
The admin SHALL be able to set the space each user's songs may take, 20 GB unless set. A user at or over it SHALL be refused new songs, with the reason; they SHALL still open, listen to, export and delete what they have. A run, a saved version and a download being prepared SHALL be refused in the same way. All of these SHALL be refused to everyone while the disk has less than 5 GB free.

#### Scenario: Over
- **WHEN** Luca's songs take 21 GB of 20 and Luca adds a song
- **THEN** it is refused, saying that the space allowed is used and the admin can help

### Requirement: The computer's state
The admin page SHALL show the graphics card's name, memory used and in all, and use; the computer's memory used and in all; and the processor's use, refreshed at least every 5 seconds while the page is open.

#### Scenario: No graphics card
- **WHEN** the server runs on the processor only
- **THEN** the page says that there is no graphics card, and shows the rest

### Requirement: The queue
The admin page SHALL list every queued and running run of every user, with its song, user, state, step, the times it is expected to start and be ready, and what it waits for. The admin SHALL be able to stop any of them, pause and resume the queue, set the limit of runs at once, and start a run that waits for graphics memory without it.

#### Scenario: Stop another user's run
- **WHEN** the admin stops Luca's running song
- **THEN** it stops, Luca's page shows it stopped, and the log names the admin

### Requirement: Users
The admin page SHALL list the users with their state, last sign-in, number of songs and space used, and SHALL let the admin add one, make a new invitation link, disable and enable one, set the space allowed, and delete one together with their songs after confirming.

#### Scenario: Delete
- **WHEN** the admin deletes Luca after confirming
- **THEN** Luca's sessions end, Luca's songs are deleted, and the space is freed

#### Scenario: Running song
- **WHEN** the admin deletes a user who has a song running
- **THEN** the run is stopped first

### Requirement: Everyone's songs
The admin page SHALL list every user's songs with their size, of which intermediate results, and last change, and SHALL let the admin delete a song's intermediate results, which keeps the recording, the choices and the exported tabs, or the whole song.

#### Scenario: Free intermediate results
- **WHEN** the admin frees the intermediate results of a finished song of 800 MB
- **THEN** the exported tabs stay downloadable, and the song needs to be processed again before it is opened in the studio

### Requirement: Run details
For a song whose run failed, the admin page SHALL show the end of its run log. After a restart, which forgets that a run failed, the log of the last run SHALL still be there to read.

#### Scenario: Failed
- **WHEN** Luca's run fails
- **THEN** the admin page shows the last lines of its log

### Requirement: Accuracy of the estimates
The admin page SHALL show how accurate the estimates were, as the time-estimates capability measures it.

#### Scenario: No runs yet
- **WHEN** no run has finished on the server
- **THEN** the page says that there is nothing measured yet

### Requirement: The log
The server SHALL log every sign-in and failed attempt, every change to users, invitations used, and songs added, run, stopped and deleted, with the time and who did it. The admin page SHALL show the latest 200 entries. The log SHALL NOT contain passwords or invitation links.

#### Scenario: Failed sign-in
- **WHEN** someone fails to sign in as `marta`
- **THEN** the log shows the time, the name tried and the address the attempt came from

### Requirement: The address to share
The admin SHALL be able to set the remote address of the server. Invitation links SHALL be made with it, and the admin page SHALL say when it is not set.

#### Scenario: Link
- **WHEN** the address is `https://studio.tail1234.ts.net` and the admin adds a user
- **THEN** the invitation link begins with that address
