# user-accounts Specification

## Purpose

Decides who may use the server from elsewhere: one admin, the people the admin invites, how they sign in and out, and which songs each of them sees.

## Requirements

### Requirement: One admin, set up on this computer
The server SHALL have exactly one admin account, named `admin`. Its password SHALL be typed in this computer's terminal, twice, and SHALL be stored only as a salted, slow hash, outside the repository. The server SHALL refuse to start until it is set.

#### Scenario: First start
- **WHEN** the server is started and no admin password is set
- **THEN** it does not start and says which command sets the password

#### Scenario: Nothing in clear
- **WHEN** the admin password has been set
- **THEN** no file of the workspace or of the repository contains it

### Requirement: A short admin password keeps the admin at home
The remote door SHALL accept the admin only if the admin password has at least 12 characters. While it is shorter, every sign-in as `admin` through the remote door SHALL be refused with that reason, whether the password given is right or wrong, and the admin page SHALL say how to set a longer one.

#### Scenario: Short password from elsewhere
- **WHEN** the admin password has 7 characters and someone signs in as `admin` through the remote door, with the right password or a wrong one
- **THEN** both are refused with the same answer: the admin password must have at least 12 characters to be used from elsewhere

#### Scenario: Warning at home
- **WHEN** the admin password is shorter than 12 characters and the admin page is opened
- **THEN** it says that the admin can sign in only on this computer, and how to change that

### Requirement: Users are added by the admin with an invitation
Only the admin SHALL add users. A user's name SHALL have 2 to 32 letters from a to z, digits and hyphens; capitals are taken as small letters everywhere, and `admin` and names Windows keeps for devices are refused. Adding one SHALL give a single-use link, valid for 48 hours, with which that person chooses their password. A new link for the same user SHALL make the earlier one and their sessions invalid.

#### Scenario: Invitation used
- **WHEN** the admin adds `marta` and Marta opens the link and chooses a password of 12 characters or more
- **THEN** Marta is signed in, and the link does not work again

#### Scenario: Two at the same moment
- **WHEN** the same link is used twice at the same moment
- **THEN** only one of the two chooses the password

#### Scenario: Same name in capitals
- **WHEN** `marta` exists and the admin adds `Marta`
- **THEN** it is refused because the name is taken

#### Scenario: Expired link
- **WHEN** a link is opened 49 hours after it was made
- **THEN** it is refused, saying that the admin can make a new one

#### Scenario: Nobody else adds users
- **WHEN** a signed-in user who is not the admin asks the server to add a user
- **THEN** it is answered 403

### Requirement: Passwords are long
A user's password SHALL have at least 12 characters and SHALL NOT be the user's name.

#### Scenario: Too short
- **WHEN** a password of 11 characters is chosen
- **THEN** it is refused with the rule, and nothing is saved

### Requirement: Failed sign-ins are slowed down
After 5 failed sign-ins for a name from one address, the server SHALL refuse every attempt for that name from that address for 15 minutes, doubling with each further failure up to a day. After 20 failed sign-ins from one address, with whatever names, it SHALL refuse every attempt from that address in the same way. It SHALL answer in the same way whether the name exists or not, and SHALL log each failure.

#### Scenario: Locked
- **WHEN** someone gives a wrong password for `marta` 5 times
- **THEN** a sixth attempt from there, even with the right password, is refused with the time until it may be tried again

#### Scenario: Many names from one address
- **WHEN** someone tries 20 names once each from one address
- **THEN** the next attempt from that address is refused, whatever the name

#### Scenario: Unknown name
- **WHEN** someone signs in with a name that does not exist
- **THEN** the answer is the same as for a wrong password

### Requirement: A stranger cannot lock people out
Failed sign-ins from one address SHALL NOT keep anyone from signing in from another, and SHALL NOT affect people already signed in. A flood of invented names SHALL NOT make the server forget a lock.

#### Scenario: Locked out on purpose
- **WHEN** a stranger elsewhere fails to sign in as `marta` many times
- **THEN** Marta still signs in from another address, and an open session of Marta goes on

#### Scenario: Flood
- **WHEN** `marta` is locked for an address and 20,000 attempts with invented names follow
- **THEN** `marta` is still locked for that address until the time that was said

### Requirement: Sessions end
A session SHALL end when the user signs out, after 14 days without use, when the user is disabled or deleted, or when the user signs out everywhere. The session cookie SHALL be unreadable by scripts, sent only to this site, and only over HTTPS through the remote door.

#### Scenario: Sign out everywhere
- **WHEN** Marta is signed in on two browsers and chooses to sign out everywhere
- **THEN** both are signed out

#### Scenario: Disabled
- **WHEN** the admin disables Marta while Marta is using the studio
- **THEN** the next request from Marta is answered 401, and Marta's runs leave the queue

### Requirement: Each user has their own songs
A user SHALL see, run, change, download and delete only their own songs; two users MAY add the same recording, each getting their own song. The admin's songs SHALL be those of `make studio`. Live updates SHALL tell a user only about their own songs, and SHALL end when the session does. Of other people's work a user SHALL be told only how many runs are ahead of theirs.

#### Scenario: Another user's song
- **WHEN** Marta asks for a song of Luca by its name
- **THEN** the answer is 404

#### Scenario: Same recording
- **WHEN** Marta and Luca add the same file
- **THEN** each has a song of their own, and running one does not run the other

#### Scenario: Waiting behind someone
- **WHEN** Marta's song waits behind one of Luca's
- **THEN** Marta's page says that one run is ahead, without Luca's name or the title of the song

#### Scenario: Live updates
- **WHEN** Luca's song changes state
- **THEN** Marta's open page is not told its name

### Requirement: A user can change their password
A signed-in user SHALL be able to change their password by giving the current one, which SHALL end their other sessions.

#### Scenario: Changed
- **WHEN** Marta changes the password on one browser
- **THEN** the other browsers of Marta are signed out and the old password no longer works
