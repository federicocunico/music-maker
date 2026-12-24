# Spec Delta

## Purpose

Shares the one graphics card of this computer among everyone who uses the server: work starts as soon as it fits, people take turns, and nothing runs out of graphics memory because of the studio itself.

## ADDED Requirements

### Requirement: A run starts when there is room
On the server, a queued run SHALL start only when the number of runs using the graphics card is below the limit and the card has as much free memory as the run is expected to need. While it waits, its song SHALL say which of the two it is waiting for, with the free and needed memory.

#### Scenario: Card used by another program
- **WHEN** a run is queued, nothing of the server runs, and another program leaves 6 GB of 24 free while a run needs 11
- **THEN** the run waits, and its song says "Waiting for graphics memory: 6 GB free, 11 GB needed"

#### Scenario: Memory freed
- **WHEN** the other program closes
- **THEN** the run starts within 15 seconds

#### Scenario: Smaller card
- **WHEN** the card has less memory in all than a run is expected to need, and nothing else uses it
- **THEN** the run starts

### Requirement: The admin sets how many runs share the card
The limit SHALL be 1 by default, and the admin SHALL be able to set it to 1 or 2. A lower limit SHALL NOT stop runs already going.

#### Scenario: Two at once
- **WHEN** the limit is 2, two songs of different users are queued and the memory is enough for both
- **THEN** both run at the same time

#### Scenario: Lowered while two run
- **WHEN** two runs are going and the admin sets the limit to 1
- **THEN** both go on, and the next one starts only when both have ended

### Requirement: Users take turns
When a place frees, the next run SHALL be that of the user who has waited longest since their last run started, and among one user's runs the one queued first. The admin SHALL take turns like everyone else.

#### Scenario: Three users
- **WHEN** A queues three songs, then B one, then C two, and the limit is 1
- **THEN** they run in the order A1, B1, C1, A2, C2, A3

#### Scenario: Admin
- **WHEN** the admin queues a song while two other users each have one waiting
- **THEN** the admin's song runs after theirs

### Requirement: A question frees the place
A run that stopped at a question SHALL free its place at once. When the question is answered and the run continued, it SHALL join its user's turns as a newly queued run of that user.

#### Scenario: Question
- **WHEN** a run stops at the question about the lineup
- **THEN** the next queued run starts without waiting for the answer

### Requirement: Work that needs no graphics card does not wait
A run whose remaining steps use only the processor SHALL start without waiting for a place, and SHALL NOT count towards the limit.

#### Scenario: After the parts question
- **WHEN** the parts question is answered while another user's song is being transcribed
- **THEN** the tab is written at once, without waiting for that transcription

### Requirement: Bars transcribed again use the queue
On the server, transcribing a few bars again SHALL wait for a place like a run, take its user's turn, and use the same memory check. While it waits, the page SHALL say so, and leaving the page SHALL take it out of the queue.

#### Scenario: During a run
- **WHEN** the limit is 1, a song is being transcribed, and another user asks to transcribe bars again
- **THEN** the bars are transcribed after that run ends or stops at a question

### Requirement: The queue survives a restart
On the server, queued runs, and runs that were going, SHALL be queued again in the same order when the server starts again, and continue from the steps already finished. Turns SHALL be remembered too. Bars being transcribed again, which only matter to an open page, SHALL NOT.

#### Scenario: Restart
- **WHEN** the server is stopped with one song running and two queued, then started again
- **THEN** the three songs are queued in the same order, and the first continues from its finished steps

### Requirement: The admin can pause the queue
The admin SHALL be able to pause the queue, which lets runs already going finish and starts no new one, and resume it.

#### Scenario: Paused
- **WHEN** the queue is paused and a user queues a song
- **THEN** the song is queued, and says that the queue is paused
