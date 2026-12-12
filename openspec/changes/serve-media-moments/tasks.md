# Tasks

## 1. Synthetic probe

- [ ] 1.1 Write a bounded probe that generates synthetic videos in a temporary directory and reads frames from them. The grid: keyframe intervals of 1, 2, 5, 10 and 60 seconds plus scene-cut-only; H.264 and HEVC; faststart, moov-at-end and fragmented layouts; `T` at the start, middle and end of a keyframe interval.
- [ ] 1.2 Make the probe measure, for each cell: wall time per stage (open, seek, decode, convert, encode), frames decoded, the label error (reported time minus the frame's own time) and the seek error (the frame's time minus `T`).
- [ ] 1.3 Make the probe report a codec that the installed encoder lacks as "not run", never as passed.
- [ ] 1.4 Add a separate restore measure on a temporary vault with a filesystem store: an evicted original, the time to the `MEDIA_RESTORING` answer, the background restore's duration, and its estimate against that duration.
- [ ] 1.5 Run the probe on the current read to record the label error before the change. Keep the run record private; the pull request states the outcome only.

## 2. Frame reads

- [ ] 2.1 Tell the owner of `keep-every-slide-change` that this change follows their section 2 where they share code, that `_sample_video_keyframes` has the same label error, and that the fix stays with them.
- [ ] 2.2 Test the evicted-original path: `MEDIA_RESTORING` in 2 seconds or less, one restore job for repeated reads, `MEDIA_RESTORING` and never `STORE_BUSY` while the restore capacity is busy, the job named in the answer and readable through `media.status`, a too-large restore reported under its own code, and the inline restore kept for callers without a deadline.
- [ ] 2.3 Test the estimate: computed from the original's size, the recorded restore throughput and the queue ahead; `unknown` before any restore has finished.
- [ ] 2.4 Pass the request deadline from the video read to `open_original`. Add the restore job on the media job store, which calls `hydrate_evicted` and waits in the queue while the capacity is busy. Record each finished restore's bytes and duration.
- [ ] 2.5 Test the exact frame read on generated short clips: the first frame at or after `T`, its own time, `T` on a keyframe, `T` past the end, and each conflicting argument.
- [ ] 2.6 Test the window read: sorted sample times, forward decoding within an interval, every frame inside the window, and no requested time reported as a frame time.
- [ ] 2.7 Test the forward-decode cap on a scene-cut-only clip: the last decoded frame, its real time, and the statement that the cap was reached.
- [ ] 2.8 Test that scene detection and face scan return the same frames and times as before, through the unchanged `_decode_frames_at`.
- [ ] 2.9 Add a new exact-frame decode helper that only the media read calls, with `at_sec`, forward decoding without conversion, sorted window sampling and the cap. Leave `_decode_frames_at` unchanged. Set the cap's default from the probe's scene-cut-only cells.
- [ ] 2.10 Test that a read reaching its deadline fails in the request and leaves no background job.

## 3. Audio read

- [ ] 3.1 Test the range rules on generated tones: defaults, the 60-second cut, the end cut, the effective range within one second, `BAD_RANGE`, `NOT_AUDIO` and `NO_AUDIO_TRACK`.
- [ ] 3.2 Test the measurement on generated signals: a 1 kHz tone lands in its band; a signal low-passed at 16 kHz shows no energy above it on the spectrogram and in the bands; a 32 kHz file stops its bands below 16 kHz.
- [ ] 3.3 Test `lossy` and its statement for one lossy codec, one lossless codec and a codec whose descriptor gives no answer.
- [ ] 3.4 Test the access and release checks against the video read's, and `MEDIA_RESTORING` for an evicted original.
- [ ] 3.5 Add the `audio` kind to `read_media`, the audio read module, the spectrogram and the band energies.
- [ ] 3.6 Test `AUDIO_DEPS_MISSING` on an install without the media extra, and that the video and image reads still work there.

## 4. Excerpt and media move

- [ ] 4.1 Test the grant: a grant with a time range fetches FLAC of that range; a grant without one fetches the whole original as before; the audio read mints a range of at most 60 seconds; a short id names a range grant unchanged; a grant with any other unexpected key is still refused.
- [ ] 4.2 Test a handle fetch: the caller's authentication, nothing filed in the vault, and `MEDIA_RESTORING` for an evicted original.
- [ ] 4.3 Add the optional time range to the signed download grant that `download_files` mints, in the same shape, and the range decode and FLAC stream to its fetch route. Tell the owner of uploads.
- [ ] 4.4 Test an audio hit's move: the window from `transcript_match_at`, the start at 0, the plain call without a matched time, and the `say` bound with the longest tool names.
- [ ] 4.5 After `keep-every-slide-change` D1 lands, give audio hits the move through `_viewable`, with the window rule from the same place as a video hit's.
- [ ] 4.6 Regenerate the MCP schema fixtures, the tool-surface contract and the hosted renders; `tests/test_mcp_schema_fidelity.py` and `tests/test_tool_surface_contract.py` pass.

## 5. Proof and delivery

- [ ] 5.1 Rerun the probe before release. It confirms the provisional targets when the label error is zero, the seek error is one frame or less, an exact H.264 1080p frame with a keyframe interval of 10 seconds or less takes 5 seconds or less at p95, every read finishes within the request budget less its reserve, and the restoring answer comes in 2 seconds or less. Record any amended target in design D4 and the spec before release.
- [ ] 5.2 Real-model check on the subscription with generated media: an agent reads an exact frame and reports its time, reads a passage's spectrogram and repeats the lossy statement, and passes on the excerpt's download handle.
- [ ] 5.3 Add a user note for the exact frame and the audio read.
