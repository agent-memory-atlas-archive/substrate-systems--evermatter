# Proposal

## Why

An agent can find a moment in a recording, but it cannot show that moment exactly or let anyone hear it.

- **A frame read can outlast its request.** When an original has been evicted from local disk, the video read restores the whole original from the media store inside the request. No deadline bounds that restore or its decrypt step, so a short window read on a long original can outlast the client's timeout.
- **Frame times are mislabelled.** The video read labels each frame with the time it asked for. The pixels come from the keyframe at or before that time, so the label can be wrong by anything from zero to one keyframe interval.
- **There is no exact frame read.** A caller that wants the frame at 12:30 must ask for a window and gets frames spread across it.
- **There is no audio read.** `read_media` serves videos, images and previews. An audio search hit gets no media move.
- **An agent cannot hear.** An agent in a hosted chat app cannot hear audio through MCP, and cannot load Evermatter's audio bytes into its own sandbox. An image and numbers are the only forms of sound that it can inspect.

## What Changes

- **No restore inside a request.** When the original is evicted, a frame or audio read starts a background restore and answers `MEDIA_RESTORING` at once. The answer carries a time estimate and names the restore job, whose status the caller can read. A second read during the restore gets the same answer, never `STORE_BUSY`. The video read passes the request deadline to the media store.
- **An exact frame at a time.** `read_media(media="video", path, at_sec=T)` returns the first frame at or after `T`, with that frame's own presentation time. A new decode helper serves only the media read. `embeddings._decode_frames_at` stays unchanged for scene detection, face scan and `keep-every-slide-change`.
- **Truthful frame times.** Every frame read reports each frame's own presentation time. A window read sorts its sample times and decodes forward through each keyframe interval, so its frames stay inside the window.
- **A bounded audio excerpt.** `read_media(media="audio", path, start_sec, end_sec)` reads at most 60 seconds of an audio file or a video's audio track. It returns the excerpt through the existing authenticated download handle that `download_files` returns. This change adds an optional time range to that handle's grant, in the same shape. Nothing is filed in the vault.
- **An acoustic measurement.** The same audio read returns a spectrogram image and one-third-octave band energies. It names the codec, the sample rate and whether the codec is lossy, and states that a lossy source cannot settle content near its band edge.
- **An audio hit's media move.** An audio search hit with a matched time gets an audio read around that time, with the window rule of a video hit's moment read.
- **Targets confirmed before release.** A bounded probe on synthetic files confirms or amends the provisional targets before release.

**Provisional targets.** For H.264 at 1080p with a keyframe interval of 10 seconds or less, one exact frame from a local original returns in 5 seconds or less at p95, with a timestamp error of one frame or less. Every video read finishes within the request budget less its delivery reserve. An evicted original gets its `MEDIA_RESTORING` answer in 2 seconds or less. The probe confirms each target or amends it, with the amendment recorded in this change, before release.

**Order.** This change follows `keep-every-slide-change` section 2 (its D1 and D2) wherever they share code: the video read in `video_frames.py` and the next-action code in `read_next_action.py`. The frame tasks land after that section, and the audio hit's move reuses its D1 window rule. This change alters neither its window rule nor its spoken lines. The keyframe sampler that feeds indexing has the same mislabel; that fix belongs to `keep-every-slide-change`. The audio read and the excerpt share no code with it and may land first.

**Out of scope.** Scene budgets, frame batching, indexing timestamps and the moment read stay with `keep-every-slide-change`. The passage at the matching line stays with `surface-cited-recording-passages`. Every other change to the download handle stays with the uploads workstream. Enabling the audio read on Cloud cells is a separate rollout.

No model runs. Every new step decodes, cuts or transforms samples deterministically, and measures one item. The audio read needs the media extra. Without it, the read fails with `AUDIO_DEPS_MISSING` and names the missing package, and every other read is unchanged. A Cloud cell serves the audio read only when its engine selection includes it.

## Capabilities

### New Capabilities

- `audio-moments`: the audio read, its excerpt handle, its measurement, and an audio hit's media move.

### Modified Capabilities

- `video-frames`: no restore inside a request, an exact frame read at a time, truthful frame times on every read, and the latency target.

## Impact

- Code: `video_frames.py`, a new exact-frame decode helper used only by the media read, `media_store.open_original` and its restore path, the download grant and its fetch route, the `read_media` command in `commands.py`, a new audio read module and `read_next_action.py`.
- Tool surface: no new tool. `read_media` gains the `audio` kind and the `at_sec` argument. The schema fixtures, the tool-surface contract, the hosted renders and the scaffold's media skill follow.
- Storage: none. An excerpt exists only while its handle is valid.
- Dependencies: this change follows `keep-every-slide-change` section 2 where they share code; its owner hears of the order in one exchange. The owner of uploads hears of the optional time range on the download grant.
