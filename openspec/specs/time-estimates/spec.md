# time-estimates Specification

## Purpose

Tells every user when their song starts and when it is ready, with times learned from real runs on this computer, and lets the admin see how accurate they were.

## Requirements

### Requirement: Each step is estimated from real runs
The time of a step SHALL be estimated as a fixed part plus a part proportional to the length of the song, for its mode, models and device, learned from the latest finished runs of that step on this computer, of any song. Until it has run, the values measured for this project SHALL be used. A step during which a model was downloaded SHALL NOT be learned from.

#### Scenario: Learned
- **WHEN** a step has finished for songs of 2, 4 and 8 minutes in 100, 160 and 280 seconds
- **THEN** a song of 6 minutes is expected to take 220 seconds for it

#### Scenario: One measurement
- **WHEN** a step has finished once, for a song of 3 minutes in 90 seconds
- **THEN** a song of 6 minutes is expected to take 180 seconds for it

#### Scenario: Never run
- **WHEN** a step has never run on this computer
- **THEN** its estimate is that of the values measured for the project

### Requirement: Finished transcriptions correct the next ones
The transcription steps of one song take longer the more notes it has. Once one of them has finished in a run, the expected time of those still to do SHALL be corrected by how much longer or shorter than expected it took.

#### Scenario: Many notes
- **WHEN** the transcription of the mix, expected to take 400 seconds, took 600, and the next one was expected to take 300
- **THEN** the next one is expected to take more than 300 seconds and at most 450

### Requirement: A running step follows its progress
While a step runs, its remaining time SHALL combine the estimate with the time taken so far and the share reported done, giving the reported share more weight as it grows.

#### Scenario: Slower than expected
- **WHEN** a step expected to take 100 seconds has run for 80 and reports half done
- **THEN** more than 20 seconds are said to remain

### Requirement: Every waiting song says when it starts and is ready
Every queued or running song SHALL show the clock time when it is expected to start, if queued, and when it is expected to be ready or, if it will stop at a question, when that question comes; both found by playing the queue forward with the limit, each user's share and every run ahead. They SHALL be updated at each change of the queue.

#### Scenario: Second in the queue
- **WHEN** the limit is 1, the running song needs 10 more minutes, and a queued song needs 20
- **THEN** the queued song says it starts in about 10 minutes and is ready in about 30

#### Scenario: Run ahead stops at a question
- **WHEN** the run ahead stops at a question
- **THEN** the times of the songs behind it move earlier at once

#### Scenario: Uncertain
- **WHEN** a song waits for graphics memory taken by another program
- **THEN** its times say that they depend on when that memory is freed

### Requirement: Times shared by two runs are learned apart
Steps that ran while another run used the graphics card SHALL be learned apart from steps that ran alone, and the queue SHALL be played forward with how much two runs slow each other on this computer, taken as twice as slow until measured.

#### Scenario: Not mixed
- **WHEN** a step ran once alone in 100 seconds and once beside another run in 190
- **THEN** its estimate alone stays 100 seconds for the same song

### Requirement: The accuracy is measured
For every run that used the graphics card and ended or stopped at a question, the server SHALL keep the time expected when it started and the time it took, without time spent waiting and leaving out runs that downloaded a model, and the admin page SHALL show the share of runs that took within 15% of their estimate, for the latest 20 runs and overall.

#### Scenario: Shown
- **WHEN** 9 of the latest 10 runs took within 15% of their estimate
- **THEN** the admin page says 9 of 10 within 15%, and lists each run with both times
