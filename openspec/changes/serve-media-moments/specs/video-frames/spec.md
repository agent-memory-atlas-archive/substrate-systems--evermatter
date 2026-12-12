## ADDED Requirements

### Requirement: A Video Read Never Restores An Evicted Original Inside The Request

A video read SHALL pass the request deadline to `media_store.open_original`. When the original is evicted, the read SHALL NOT restore it inside the request. It SHALL queue one background restore job for that original on the media job store and answer `MEDIA_RESTORING` in 2 seconds or less. A restore that can never succeed SHALL reach the caller under the store's own code.

#### Scenario: An evicted original

- **WHEN** a client calls `read_media` for a video whose original is evicted from local disk
- **THEN** the call answers `MEDIA_RESTORING` in 2 seconds or less and names the call to retry
- **AND** a restore job for that original is queued or running

#### Scenario: A refused restore

- **WHEN** the media store refuses the restore because the original exceeds the whole restore capacity
- **THEN** the call answers with the store's own refusal code, not `MEDIA_RESTORING`, and the job ends

### Requirement: The Restoring Answer Names Its Job And An Estimate

`MEDIA_RESTORING` SHALL name the restore job and the `media.status` read that reports its state. It SHALL carry a time estimate computed from the original's size, the recent restore throughput and the queue ahead of the job. With no recent restore, the estimate SHALL read `unknown`, never 0. A read while the job is queued or running SHALL get `MEDIA_RESTORING` with the same job, never `STORE_BUSY`, and SHALL start no second job.

#### Scenario: A second read during the restore

- **WHEN** a client repeats the call while the restore runs
- **THEN** the call answers `MEDIA_RESTORING` with the same job and a fresh estimate, and no second restore starts

#### Scenario: The restore capacity is busy

- **WHEN** a read arrives for an evicted original while another read holds the restore capacity
- **THEN** the call answers `MEDIA_RESTORING`, not `STORE_BUSY`, and the restore job waits in the queue

#### Scenario: No restore has run yet

- **WHEN** the first restore on a vault is queued
- **THEN** the answer's estimate reads `unknown`

### Requirement: An Exact Frame At A Time

`read_media(media="video", path, at_sec=T)` SHALL return one frame: the first frame whose presentation time is at or after `T`. The read SHALL seek to the keyframe at or before `T` and decode forward without converting frames to images until that frame, through a decode helper that only the media read calls. The metadata SHALL report `requested_at` and the frame's own `time`. The frame SHALL lie at most one frame after `T`.

#### Scenario: A frame between keyframes

- **WHEN** a client asks for `at_sec` 750 in a video whose keyframes fall every 10 seconds
- **THEN** the read returns the first frame at or after 750 seconds, not the keyframe at 740 seconds
- **AND** the reported `time` is that frame's own presentation time

#### Scenario: A time past the end

- **WHEN** a client asks for an `at_sec` at or past the video's end
- **THEN** the call fails with `BAD_RANGE` naming the video's duration

### Requirement: Other Frame Decoders Stay Unchanged

`embeddings._decode_frames_at` SHALL keep its behaviour. Scene detection and face scan SHALL keep calling it, and SHALL NOT call the media read's exact-frame helper.

#### Scenario: Scene detection after this change

- **WHEN** scene detection decodes the frames of a video after this change
- **THEN** it returns the same frames at the same times as the release before this change

### Requirement: The Exact Frame Argument Stands Alone

`at_sec` SHALL NOT be combined with `start_sec`, `end_sec` or a `max_frames` above 1. Such a call SHALL fail with `BAD_RANGE` and name the conflicting arguments.

#### Scenario: A time and a window together

- **WHEN** a client sends `at_sec` with `start_sec` and `end_sec`
- **THEN** the call fails with `BAD_RANGE` and names `at_sec` and the window arguments

### Requirement: Every Frame Read Reports Each Frame's Own Time

Every video read SHALL report each returned frame's decoded presentation time, never the time it asked for. A window read SHALL sort its sample times and keep decoding forward within a keyframe interval. It SHALL seek again only when the next sample time lies past the next keyframe. Every returned frame SHALL lie inside the window.

#### Scenario: A window shorter than a keyframe interval

- **WHEN** a client reads a 4-second window that starts 3 seconds after a keyframe, in a video whose keyframes fall every 10 seconds
- **THEN** every returned frame's presentation time lies inside the window
- **AND** no returned frame is the keyframe before the window

### Requirement: Forward Decoding Is Capped

A frame read SHALL cap forward decoding from a keyframe at a frame count that the configuration sets. When the cap is reached before the target time, the read SHALL return the last decoded frame with its real time, and SHALL say that the cap was reached before the target.

#### Scenario: Keyframes only at scene cuts

- **WHEN** a client asks for a time 5 minutes after the last keyframe in a video that places keyframes only at scene cuts
- **THEN** the read returns the last frame it decoded within the cap, with that frame's real time
- **AND** the reply says that the cap was reached before the requested time

### Requirement: A Video Read Finishes Within Its Request Budget

These targets SHALL hold until the probe confirms or amends them before release. For H.264 at 1080p with a keyframe interval of 10 seconds or less, one exact frame from a local original SHALL return in 5 seconds or less at p95, with a timestamp error of one frame or less. Every video read SHALL finish within the request budget less its delivery reserve. A read that cannot finish SHALL fail in the request and leave no background job.

#### Scenario: An exact frame near the end of a long recording

- **WHEN** a client asks for a frame near the end of a two-hour local H.264 1080p recording with a 10-second keyframe interval
- **THEN** the read returns in 5 seconds or less, with the frame's own time

#### Scenario: A read that runs out of time

- **WHEN** a frame read reaches the request deadline before it finishes
- **THEN** the call fails in the request and names the reason, and no background job is left running for it
