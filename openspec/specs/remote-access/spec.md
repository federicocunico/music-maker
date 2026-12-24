# remote-access Specification

## Purpose

Lets the studio run as a service on this computer, used here as today and, through a second door that Tailscale Funnel reaches, by signed-in people elsewhere.

## Requirements

### Requirement: The local studio is unchanged
`make studio` SHALL behave as before this change: it listens on this computer only, asks nobody to sign in, shows one list of songs and has no admin page.

#### Scenario: Studio as before
- **WHEN** the user runs `make studio`
- **THEN** the studio opens without a sign-in page and the songs of the workspace are listed

#### Scenario: No remote door
- **WHEN** `make studio` is running
- **THEN** nothing listens on the remote door's port

### Requirement: The server has two doors on this computer
`make server` SHALL listen on two ports of this computer only: the local door, which needs no sign-in and acts as the admin, and the remote door, which is meant for Tailscale Funnel. Neither port SHALL answer the computer's network address. The local door SHALL refuse a request that was sent to another name than this computer's own, or that was forwarded by a tunnel, so that publishing it by mistake gives nobody the admin's rights.

#### Scenario: Local door
- **WHEN** the server runs and the browser on this computer opens the local door
- **THEN** the studio opens as the admin, with the admin page available

#### Scenario: Network address
- **WHEN** another computer of the local network connects to either port by this computer's address
- **THEN** the connection is refused

#### Scenario: The wrong door published
- **WHEN** Funnel is pointed at the local door by mistake and someone opens the public address
- **THEN** every request is answered 403

### Requirement: The remote door needs a signed-in account
Every request through the remote door SHALL be refused unless it carries a valid session, except the pages themselves, signing in, and accepting an invitation. Live updates, sound and downloads SHALL be refused in the same way.

#### Scenario: Not signed in
- **WHEN** a request without a session asks the remote door for the songs, the live updates, a recording or a file
- **THEN** it is answered 401 and nothing about any song is told

#### Scenario: The page itself
- **WHEN** a browser that is not signed in opens the remote address
- **THEN** the sign-in page is shown

### Requirement: The remote door refuses other websites
The remote door SHALL refuse a request that comes from another website, as the local door does, and SHALL tell the browser not to show its pages inside another website.

#### Scenario: Another origin
- **WHEN** a request through the remote door carries an `Origin` other than the address it was sent to
- **THEN** it is answered 403

#### Scenario: Framing
- **WHEN** any page is answered through the remote door
- **THEN** the answer forbids showing it in a frame of another website

### Requirement: What remote users send is limited
Through the remote door, a recording SHALL be refused above 500 MB, a Guitar Pro file above 50 MB, any other request above 8 MB, and a request that needs no session above 8 KB, while it arrives and not after. A recording longer than 20 minutes SHALL be refused before it is decoded, as a link to one is. A file sent as a recording SHALL be read only as one of the supported kinds of audio, whatever it contains, so that it cannot make the server open other files or addresses.

#### Scenario: Too large
- **WHEN** a remote user sends a recording of 2 GB
- **THEN** it is refused once 500 MB have arrived, and nothing of it is kept

#### Scenario: Small file, ten hours
- **WHEN** a remote user sends a file of 6 MB that holds ten hours of silence
- **THEN** it is refused as longer than 20 minutes, and it is never written out as sound

#### Scenario: A playlist named as a song
- **WHEN** a user sends a file named `song.mp3` that contains a playlist naming a file of this computer
- **THEN** it is refused as not being a recording, and that file is not read

### Requirement: One user cannot take the server from the others
Work done by the server itself for its pages, which is adding songs, preparing downloads, writing Guitar Pro files, compressing sound and drawing waveforms, SHALL be limited to a few at once for each user and overall, with a time limit for each program it starts. Beyond that a request SHALL wait briefly and then be answered 429. The admin's own requests at the local door SHALL NOT wait for those of other users.

#### Scenario: Many at once
- **WHEN** a signed-in user sends 50 requests at once that each prepare a download
- **THEN** a few are worked on, the others are answered 429, and the admin page still opens at the local door

### Requirement: Remote users get files, not folder names
Through the remote door, the studio SHALL NOT show folders of this computer, also in the reasons why something failed. Where the local studio names a folder, the remote one SHALL offer the files for download, and a failed run SHALL say that the admin can read its details.

#### Scenario: Exported tab
- **WHEN** a remote user exports a version of a tab
- **THEN** the page offers the written files for download and names no folder

#### Scenario: Failed run
- **WHEN** a remote user's run ends unexpectedly
- **THEN** the message says that the details are on the admin page, and no path is shown

### Requirement: Going online is one command
The project SHALL offer one command that publishes the remote door with Tailscale Funnel and one that withdraws it, and SHALL tell the user what to do when Tailscale is missing or not signed in.

#### Scenario: Online
- **WHEN** Tailscale is installed and signed in, and the user runs the command to go online
- **THEN** the remote door is reachable at the computer's `ts.net` address and the command prints that address

#### Scenario: Tailscale missing
- **WHEN** Tailscale is not installed and the user runs the command to go online
- **THEN** the command says where to get Tailscale and changes nothing
