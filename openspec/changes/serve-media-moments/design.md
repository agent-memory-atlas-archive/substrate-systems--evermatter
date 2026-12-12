# Design

## Context

- `read_media` (`commands.py`) selects on the closed kinds `video`, `image` and `preview`. The video read calls `video_frames.sample_stream`, which computes evenly spaced times across the span and decodes one frame for each.
- `embeddings._decode_frames_at` seeks to each time with `backward=True` and converts the first decoded frame. The seek lands on the keyframe at or before the time. `sample_stream` still labels the frame with the time it asked for, so the label is wrong by zero to one keyframe interval. Scene detection in `embeddings.py` and face scan in `face_scan.py` call the same helper.
- `embeddings._sample_video_keyframes` has the same mislabel, and its times feed the indexing timestamps. That sampler belongs to `keep-every-slide-change`.
- The video read has no argument for one time.
- `read_next_action._viewable` offers `read_media` with the hit's media kind. `read_media` has no `audio` kind, so an audio hit gets no move.
- `download_files` returns an authenticated download handle (a link or a command) for a stored original. Its signed grant names one original and expires within minutes. `download_links.py` maps a short id to that grant.
- Agents in hosted chat apps cannot hear audio through MCP. They also cannot fetch Evermatter's bytes into their own code sandbox. They can read an image and numbers.
- `keep-every-slide-change` section 2 adds a window to a video hit's move (its D1) and spoken lines to a windowed read (its D2).

### Findings on the slow window read

The read was traced at v0.240.0, on the code paths below.

1. `video_frames.py` opens the original with `media_store.open_original(read=True)` and passes no deadline.
2. When the original is evicted, `open_original` restores it inline through `_hydrate`, which takes no deadline. The decrypt step in `_decrypted_chunks` runs without one too. The restore reads the whole original, so its cost grows with the file.
3. The frames path never reads the request budget (`request_budget.py`). Image view, by contrast, decodes in a child process that the request deadline bounds (`image_view._decode_in_child`).
4. Decode cost does not grow with the file's length. Lock and slot waits were ruled out.

The root cause is the inline restore of an evicted original, with no deadline. The mislabelled frame times are a second, separate defect.

## Goals / Non-Goals

**Goals**
- Keep every video and audio read inside its request, whether or not the original is on local disk.
- Return the first frame at or after a given time, with its own time.
- Make every frame read report each frame's own time.
- Give an agent a bounded audio excerpt that a person can play, without filing anything.
- Give an agent that cannot hear a measurement it can read: a spectrogram and band energies.
- Give an audio hit a media move.

**Non-Goals**
- Scene detection, frame budgets, batches, re-detection and the indexing sampler's timestamps (`keep-every-slide-change`).
- The spoken lines of a window and the window rule of a hit's move (`keep-every-slide-change` D1 and D2). This change reuses them.
- The passage at a matching line (`surface-cited-recording-passages`).
- Any change to the download handle beyond the optional time range of D6 (the uploads workstream).
- Audio search, speech recognition and diarization.
- Filing an excerpt or a spectrogram as a Source.
- Enabling the audio read on Cloud cells. Their engine selection decides, as it does for the video read.

## Decisions

### D1. An evicted original is restored in the background, never in the request

A video read, an audio read and a fetch of an excerpt handle pass the request deadline to `open_original`. When the original is evicted, a request-bound read does not call `_hydrate`. It asks for a restore job for that original and answers in 2 seconds or less with `MEDIA_RESTORING`.

- **The restore job.** One restore job runs per original, on the existing media job store. It calls `hydrate_evicted`. While a read or another job holds the restore capacity, the job waits in the queue; it does not fail.
- **The answer.** `MEDIA_RESTORING` says "restoring, retry later", names the call to retry and names the restore job. `media.status` reads that job's state.
- **The estimate.** The answer carries a time estimate: the original's size divided by the recent restore throughput, plus the queue ahead of it. The store records each finished restore's bytes and duration for this. With no recent restore, the estimate reads `unknown`, never 0.
- **A second read.** A read while the job is queued or running gets `MEDIA_RESTORING` with the same job and a fresh estimate. It never gets `STORE_BUSY`, and it starts no second job.

`open_original` keeps its inline restore for callers that pass no deadline, such as media jobs. A restore that can never succeed, such as `MEDIA_HYDRATION_TOO_LARGE`, reaches the caller under its own code and ends the job.

Why not restore with a deadline: a restore cut at the deadline throws away its work, and the next read starts again. A background restore finishes once and serves every later read.

### D2. One exact frame at a time

`read_media(media="video", path, at_sec=T)` returns one frame. The read seeks to the keyframe at or before `T`. It decodes forward without converting frames to images, and converts only the first frame whose presentation time is at or after `T`. Its metadata reports `requested_at` and that frame's own `time`.

A new decode helper does this, and only the media read calls it. `embeddings._decode_frames_at` stays unchanged, because scene detection and face scan depend on its behaviour.

`at_sec` cannot be combined with `start_sec`, `end_sec` or a `max_frames` above 1. Such a call fails with `BAD_RANGE` and names the conflict. `at_sec` below 0 or at or past the end fails with `BAD_RANGE` and names the duration.

**Timestamp error.** The reported time is the converted frame's own presentation time, so the label error is zero. The frame lies at most one frame after `T`.

**Forward-decode cap.** Some encodes place keyframes only at scene cuts, so one keyframe interval can last minutes. The read caps forward decoding at a frame count that the probe in task 1 sets. When the cap is hit, the read returns the last decoded frame, reports its real time, and says that the cap was reached before `T`.

### D3. Every frame read reports its own times

Every video read reports each frame's decoded presentation time, never the time it asked for. A window read uses the helper of D2 and sorts its sample times. Within one keyframe interval it keeps decoding forward to the next sample time instead of seeking again. It seeks only when the next sample time lies past the next keyframe. Each returned frame lies inside the window, and the forward-decode cap of D2 applies.

This makes the existing "Windowed Sampling" promise true of the frames, not only of their labels. The indexing sampler keeps its mislabel until `keep-every-slide-change` fixes it.

### D4. Latency targets

These targets are provisional. Task 1's probe confirms or amends each one before release, and an amendment is recorded here.

- **Exact frame.** For H.264 at 1080p with a keyframe interval of 10 seconds or less, one exact frame from a local original returns in 5 seconds or less at p95.
- **Timestamp error.** One frame or less, as D2 states.
- **Restoring answer.** `MEDIA_RESTORING` comes in 2 seconds or less.
- **Every video read.** A read finishes within the request budget less its delivery reserve. The worst-case decode cost is one keyframe interval per returned frame, bounded by the cap.

A read that cannot finish within the deadline fails in the request with a reason. It never moves to a background job.

### D5. One audio read

`read_media(media="audio", path, start_sec, end_sec)` reads a range of an audio file, or the first audio track of a video. The path's extraction kind in `media_types.py` must be `audio` or `video`; any other file fails with `NOT_AUDIO`. A file without an audio track fails with `NO_AUDIO_TRACK`.

- **Range.** A missing `start_sec` reads from 0. A missing `end_sec` reads to 60 seconds after `start_sec`. A range longer than 60 seconds is cut to its first 60 seconds. A range past the end is cut at the end. The reply reports the requested and the effective range. Invalid ranges fail with `BAD_RANGE`, as the video read does.
- **Accuracy.** The read decodes from the packet before `start_sec` and trims at the sample. The effective range matches the request to within one second.
- **Reply.** One metadata block, one spectrogram image (D7) and one excerpt handle (D6). The metadata names the path, duration, ranges, codec, sample rate, channel count, `lossy`, the band energies, the peak and the RMS level.
- **Access.** The read applies the vault confinement, access and release checks of the video read of the same file. A caller who cannot read the file's original gets no audio.
- **Soft fail.** Without the media extra, the read fails with `AUDIO_DEPS_MISSING` and names the package. The video and image reads are unchanged.

60 seconds bounds the excerpt and the decode work. It covers a musical passage under discussion and a hit's 30-second window.

### D6. The excerpt uses the existing download handle

The excerpt uses the authenticated download handle that `download_files` returns, with no new handle shape. This change adds one optional field to that handle's signed grant: a time range of the named original, in seconds. A grant with no range field names the whole original. The signed-grant check accepts the range field and keeps refusing any other key that it does not expect, because a signed credential fails closed. The short id in `download_links.py` names the grant unchanged.

When a client fetches a handle whose grant holds a range, the service decodes that range, encodes FLAC and streams it. It keeps nothing in the vault. The audio read mints the grant only for the effective range of D5, so a fetch never decodes more than 60 seconds.

FLAC keeps the decoded samples without a second lossy generation, so an excerpt of a lossy source adds no new loss. The raw samples of 60 seconds of 16-bit stereo audio at 48 kHz take about 11.5 MB, and FLAC stores them in less.

The excerpt is not a Source and gets no page. An agent that wants to keep a passage saves its time range in its notes.

### D7. The measurement an agent can read

**Spectrogram.** A short-time Fourier transform over the effective range, with a Hann window sized to give bins near 10 Hz at the file's sample rate. The image is a PNG with a linear frequency axis from 0 to the Nyquist frequency, time across, and level in dBFS on a fixed scale. It has labelled axes in kHz and seconds, so a model can read values off it. Its longest edge is 1,024 pixels. PNG keeps fine detail that JPEG would smear near the band edge.

**Band energies.** One-third-octave bands with the base-10 nominal centres of IEC 61260-1, from 20 Hz to 20 kHz, cut at the Nyquist frequency. Each band reports its RMS level in dBFS for each channel over the range. The read also reports the peak and the RMS level of each channel.

**Lossy codecs.** `lossy` comes from the decoder's codec descriptor: `true`, `false` or `unknown`. When it is `true`, the reply states that lossy encoders often remove content near and above a cut-off, so this measurement cannot settle what the recording held near its band edge. When it is `false`, the reply states that a lossless file can still hold audio that was lossy at an earlier stage.

The read only measures. It names no instrument, genre or quality grade; the agent interprets.

### D8. An audio hit's media move

Adding `audio` to `read_media`'s kinds gives audio hits a move through `_viewable` with no new branch. When the hit carries `transcript_match_at`, the move adds the window of `keep-every-slide-change` D1: 15 seconds each side, starting no earlier than 0. A hit without a matched time keeps the plain call, which reads the first 60 seconds. The move's `say` stays within its bound. D8 reuses the D1 window rule from one place, not a second copy.

### D9. Order and ownership

- This change follows `keep-every-slide-change` section 2 (its D1 and D2) wherever they share code. They share the video read in `video_frames.py` and the next-action code in `read_next_action.py`.
- Section 2 of the tasks (D2, D3) lands after that section. D8 reuses that section's D1 window rule, so task 4.5 lands after it too.
- The indexing sampler's mislabel belongs to `keep-every-slide-change`. This change reports it to that owner and does not fix it.
- Section 3 (D5, D7) and the excerpt (D6) share no code with `keep-every-slide-change` and may land first.

## Risks / Trade-offs

- **A restore never finishes.** A too-large restore leaves the original evicted. Mitigation: the refusal reaches the caller under its own code, and a later read starts the restore again.
- **A restore estimate is wrong.** Throughput varies with the store and the network. Mitigation: each read recomputes the estimate, and `media.status` reports the job's real state.
- **Scene-cut-only encodes.** One keyframe interval can last minutes. Mitigation: the forward-decode cap, with the real time reported when it is hit.
- **The 60-second cap is too short for a long passage.** Mitigation: an agent reads consecutive ranges. Each read reports its effective range.
- **A spectrogram misread by a model.** Mitigation: the band energies give the same facts as numbers, and the lossy statement travels with both.

## Migration Plan

No stored data changes. The video read's times change from requested times to decoded times; a caller that compared them by equality sees decoded values. Rollback: revert the read changes; nothing was filed.
