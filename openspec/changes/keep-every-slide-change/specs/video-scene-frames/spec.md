## MODIFIED Requirements

### Requirement: Visual-Change Scene Detection

With scene frames enabled, the system SHALL choose a video's CLIP keyframes by anchor-based visual-change detection with a minimum scene duration. Detection SHALL compare I-frames by an average hash and a grayscale histogram, or fall back to uniform sampling. Each scene SHALL contribute the frame nearest its temporal midpoint. Above the scene budget, the weakest boundaries SHALL merge first. The worker SHALL hold a bounded batch of decoded frames. Detection SHALL use only PyAV, Pillow and numpy.

#### Scenario: Slide change becomes a scene boundary

- **WHEN** a screen recording contains a hard visual change (e.g. a slide flip) and scene frames are enabled
- **THEN** a scene boundary is detected at that change and the resulting scenes' representative timestamps carry the video's CLIP vectors

#### Scenario: Talking-head video yields few scenes

- **WHEN** a video is visually static (jittering near-duplicate frames) for its whole duration
- **THEN** detection yields a single scene rather than fragmenting on jitter

#### Scenario: Flicker does not fragment scenes

- **WHEN** a visual change reverts within the minimum scene duration (A→B→A flicker or a fade)
- **THEN** the boundaries merge and at most one scene boundary results

#### Scenario: Cap merges weakest boundaries

- **WHEN** more scenes are detected than the video's scene budget
- **THEN** adjacent scenes with the smallest boundary change scores merge until the budget is met, preserving the strongest boundaries

#### Scenario: Fallback to uniform sampling

- **WHEN** the metrics pass fails, the duration is unknown, or too few I-frame candidates decode
- **THEN** the existing uniform seek-sampling path supplies the candidates and processing completes as today

#### Scenario: Decoded frames stay bounded

- **WHEN** a video yields 120 scenes
- **THEN** the worker holds at most one batch of decoded frames at a time, and each scene still gets its vector and its stored frame

### Requirement: Persisted Scene Frames

The system SHALL persist a bounded JPEG per detected scene in `<video-filename>.frames/` beside the video, named `scene-<NNN>-t<ms>ms.jpg`. Each frame's sidecar SHALL carry `media_type: image`, `evidence_file`, `extracted_by: pending`, `parent_media`, `frame_ts` in seconds and `frame_clock: file`, which states that the frame holds the picture of the time it names. Frames SHALL be ordinary vault files that `get`, `list_directory`, `audit` and `/download` reach. A frame SHALL lose its picture only when its JPEG is missing, and processing other than re-detection SHALL trash no frame.

#### Scenario: Frames and sidecars are written per scene

- **WHEN** a video is processed with scene frames enabled and N scenes are detected
- **THEN** N JPEGs and N sidecars exist in the video's `.frames/` directory, each sidecar
  pointing at its JPEG via `evidence_file` and at the video via `parent_media` with its
  `frame_ts` and `frame_clock: file`

#### Scenario: Re-processing replaces owned frames

- **WHEN** a video's bytes change and it is re-processed (re-upload or backfill)
- **THEN** the frames that name the earlier bytes are removed with their sidecars before the new
  set is written, frames without a video hash stay, and removed sidecars are purged from the text index

#### Scenario: Processing again keeps frames of the current bytes

- **WHEN** a video whose stored frames name its current bytes is processed again
- **THEN** no stored frame is removed, and only picture-vector times without a frame gain one

### Requirement: Soft-Fail Degradation

The scene-frame path SHALL soft-fail. A frame-write failure (unwritable directory, encode error) SHALL be logged and MUST NOT prevent the video's CLIP vectors from being indexed; a total detection failure SHALL fall back to the uniform sampler. Scene processing SHALL only run when the CLIP path is available (`EVERMATTER_DISABLE_CLIP` unset and CLIP importable). A detection setting that is unparseable or outside its valid range SHALL fall back to its built-in default.

#### Scenario: Frame write fails but vectors persist

- **WHEN** writing scene JPEGs fails while scene frames are enabled
- **THEN** the failure is logged, the video's scene-aware CLIP vectors are still upserted, and the worker does not raise

#### Scenario: Unparseable tuning value falls back

- **WHEN** a detection setting holds a non-numeric value
- **THEN** the built-in default is used and processing proceeds

### Requirement: Idempotent Backfill

With scene frames enabled, `backfill-media` SHALL regenerate scene frames and scene-aware vectors for a video without a frame of its current bytes, including videos indexed by the earlier uniform sampler. A set SHALL be complete only when the video has picture vectors and each vector time has a frame. Without detecting again, it SHALL encode missing vectors at stored frame times and add missing frames at vector times. It SHALL skip complete sets. A dry run SHALL name the pending scene work.

#### Scenario: Legacy video is upgraded once

- **WHEN** `backfill-media` runs twice with scene frames enabled over a video indexed by the old
  uniform sampler with no persisted frames
- **THEN** the first run writes frames and replaces the video's ClipIndex rows with scene-aware
  ones, and the second run makes no changes

#### Scenario: An old frame set without video hashes is kept

- **WHEN** a video's stored frames carry no video hash, and `backfill-media`, a startup scan or a job for a touched file processes it
- **THEN** those frames stay as frames of the current bytes, and the job only adds frames at stored vector times without one

#### Scenario: Lost picture vectors are rebuilt from the stored frames

- **WHEN** a video's frames name its current bytes, its picture vectors are missing, and the startup scan or `backfill-media` processes it
- **THEN** the job stores vectors at the stored frame times, detects nothing, writes no frame, and the video then counts as complete

#### Scenario: A rebuild meets a time the video does not show

- **WHEN** a video's picture vectors are missing and one stored frame is named in raw container time past the video's end
- **THEN** that time gets no vector, the other times get theirs, and the video gets the verdict "needs re-detection" for the hash its page records
- **AND** `status` reports the verdict, the video's page and job keep their states, and the startup scan does not queue the video again in process or inline mode

#### Scenario: A partial frame set is completed

- **WHEN** a video's frame commit stopped after its first batch, a detection setting then changed, and `backfill-media` runs with scene frames enabled
- **THEN** the frames from the first batch stay with their names and pages, each other stored picture-vector time gains a frame, the vectors stay as stored, and a second run makes no changes

#### Scenario: A frame whose picture is missing is kept and reported

- **WHEN** one stored frame's page remains and its JPEG is missing, and `backfill-media` runs with scene frames enabled or a job processes the video
- **THEN** no frame is added and no page moves to the trash
- **AND** `status` for the video names that frame without a picture and reports `needs_redetection: true`
- **AND** once a finished re-detection kept that frame, because a page links to it or its time no longer decodes, `status` still names it but no longer reports `needs_redetection` for it

#### Scenario: An evicted frame keeps its picture

- **WHEN** the media store evicted one stored frame's JPEG, and a job, `backfill-media` or a re-detection at unchanged settings runs
- **THEN** the frame counts as holding its picture: nothing is added or trashed, and `status` names no frame without a picture
- **AND** a frame whose state cannot be read, or whose page names an object in a store this process cannot see, counts as holding its picture too

### Requirement: Default-Off and Byte-Identical When Unset

Scene detection and frame persistence SHALL change no behavior unless `EVERMATTER_VIDEO_SCENE_FRAMES` is set. With the flag unset, video CLIP indexing SHALL use the uniform sampler, whose keyframes name the time of the frame they decoded. No files SHALL be written, and no `find` hit SHALL carry a scene frame.

#### Scenario: Flag unset leaves the video path unchanged

- **WHEN** a video is processed with `EVERMATTER_VIDEO_SCENE_FRAMES` unset
- **THEN** the uniform sampler selects the keyframes, its ClipIndex rows hold their decoded times, and no
  `.frames/` directory is created

## ADDED Requirements

### Requirement: Scene Budget Follows Video Length

A video's scene budget SHALL be the larger of the keyframe cap and the smaller of the ceiling and its minutes times the frames per minute. The keyframe cap SHALL be 40 unless `EVERMATTER_MAX_VIDEO_KEYFRAMES` sets it. The ceiling SHALL default to the keyframe cap. On an exact-v4 vault the budget SHALL NOT exceed the catalog's picture-sample capacity for one item.

#### Scenario: A long presentation keeps its slide changes

- **WHEN** a 60-minute recording holds 80 distinct slides, each shown for at least 20 seconds
- **AND** the install sets 2 frames per minute and a ceiling of 120, within the frame limit
- **THEN** 80 scenes are kept, one per slide

#### Scenario: A short video keeps the keyframe cap

- **WHEN** a 15-minute video yields 55 detected scenes, with a keyframe cap of 40, 2 frames per minute and a ceiling of 120
- **THEN** the budget is 40 and 40 scenes are kept

#### Scenario: A default install keeps the keyframe cap

- **WHEN** no ceiling is configured, the keyframe cap is 40, and a 90-minute video yields 70 detected scenes
- **THEN** 40 scenes are kept

#### Scenario: A keyframe override above the limit keeps its budget

- **WHEN** an install sets `EVERMATTER_MAX_VIDEO_KEYFRAMES` to 300, sets no ceiling, and the built-in frame limit is 120
- **THEN** a 10-minute video's budget is 300, as today

#### Scenario: An exact-v4 vault keeps the catalog's capacity

- **WHEN** an exact-v4 vault's ceiling is 120 and its catalog holds 40 picture samples for one item
- **AND** a 90-minute video yields 70 detected scenes
- **THEN** 40 scenes are kept

### Requirement: Scene Budget Settings Stay In Range

A ceiling above the built-in frame limit SHALL be read as that limit. The frames per minute SHALL be a number from 0 to 60, and a value outside that range SHALL be read as its default of 2.

#### Scenario: A ceiling above the limit is read as the limit

- **WHEN** an install sets the ceiling to 500 and the built-in frame limit is 120
- **THEN** the ceiling in force is 120

#### Scenario: Frames per minute above the range read as the default

- **WHEN** an install sets 600 frames per minute
- **THEN** the frames per minute in force are 2

### Requirement: Frames Commit In Bounded Batches

Outside an exact-v4 vault, the system SHALL commit a video's frames in batches of at most 40, each in its own hold of the vault boundary. A commit SHALL add a frame for each picture-vector time without one and SHALL NOT remove a stored frame of the video's current bytes. Before the first batch, it SHALL remove frames of earlier video bytes, at most 40 per hold. A re-detection SHALL trash each unmatched frame in its own hold. An exact-v4 vault SHALL commit a video's frames in one batch.

#### Scenario: A long video commits in several holds

- **WHEN** a file-mode vault commits 120 frames for one video
- **THEN** the frames commit in 3 batches, each in its own hold, and a foreground save can commit between two batches

#### Scenario: A failed later batch keeps the earlier frames

- **WHEN** a video's second batch fails to commit
- **THEN** the first batch's frames stay, and the video does not count as done

#### Scenario: A changed video clears in bounded holds

- **WHEN** a file-mode vault processes a video whose 120 stored frames name its earlier bytes
- **THEN** the worker removes them in 3 holds before the first new batch, and a foreground save can commit between two holds

#### Scenario: A save waits for one frame at most

- **WHEN** a foreground save arrives while the job moves unmatched frames to the trash
- **THEN** the save gets the vault boundary after the frame being moved, before the next one

### Requirement: Detection Settings Are Configuration

Each detection setting SHALL be read from its environment variable, then from the install's configuration file, then from its built-in default. The settings SHALL be the change threshold, the histogram threshold, the minimum scene length, the frames per minute and the ceiling. A changed setting SHALL apply to videos processed after the change and SHALL NOT re-process a stored video.

#### Scenario: An install tunes its own detection

- **WHEN** an install's configuration file sets the histogram threshold to 0.2 and no environment variable sets it
- **THEN** that install's detector uses 0.2, and another install without the setting uses the default

#### Scenario: The environment wins over the file

- **WHEN** the environment sets the minimum scene length to 6 and the configuration file sets it to 3
- **THEN** the detector uses 6

#### Scenario: A stored video is left as it was

- **WHEN** a detection setting changes after a video was processed
- **THEN** that video's frames are unchanged until the owner re-detects it

### Requirement: Keyframes Show The Time They Name

Each keyframe that the system indexes or stores from a video SHALL name the time of the frame it decoded, counted from the start of the file. A scene's keyframe SHALL be the frame at that scene's representative time, and a read by a stored frame's time SHALL return that frame's picture. Uniform samples that decode to one frame SHALL yield one keyframe.

#### Scenario: A slide keeps its own picture

- **WHEN** a 29.97 frames-per-second recording shows a different slide in each keyframe interval and is processed with scene frames enabled
- **THEN** each stored frame shows the slide on screen at the time the frame names

#### Scenario: A stored time reads the same picture

- **WHEN** a stored frame's time, in whole milliseconds, is used to decode its video again
- **THEN** the decoded picture is that frame's own, not the keyframe before it

#### Scenario: A recording that starts late

- **WHEN** a transport stream's first video timestamp is far above zero and the recording is processed
- **THEN** its keyframe times count from the start of the file, and each keyframe shows the picture at its time

#### Scenario: Sound starts before the first picture

- **WHEN** a clip's sound starts at 0 and its first picture at 4 seconds
- **THEN** its first keyframe names 4 seconds, so its pictures and its transcript keep one clock

#### Scenario: A frame is written only where its read landed

- **WHEN** scene detection keeps a scene and the exact read of its frame time lands more than 1 ms away, or raises
- **THEN** that scene gets neither a picture vector nor a frame, and every frame written carries `frame_clock: file`

#### Scenario: A uniform sample names the frame it got

- **WHEN** the uniform sampler asks for a time between two keyframes
- **THEN** the keyframe names the earlier keyframe's time, whose picture it holds

#### Scenario: A video with one keyframe

- **WHEN** every uniform sample of a video decodes to the same frame
- **THEN** the video has one keyframe and one picture vector

### Requirement: Owner Re-Detection Of Stored Videos

The media command SHALL offer a `redetect-scenes` operation that queues one job per named video; its reply SHALL first name each video queued. A job SHALL first remove frames of earlier video bytes. It SHALL keep each frame that holds a detected scene's time and picture, add the other detected scenes, and then trash each unmatched frame that no page links to. A job whose scenes and frames all match SHALL write nothing. It SHALL refuse on exact-v4, or when scene frames or picture search are off.

#### Scenario: A stored presentation gains its slides

- **WHEN** a video holds 40 stored frames that carry `frame_clock: file`, the install's ceiling is now 120, and the owner re-detects it
- **THEN** the stored frames at detected times keep their names and pages, the other detected times gain frames, and the unmatched frames move to the trash
- **AND** the job reports the frames kept, added and trashed

#### Scenario: A linked frame stays

- **WHEN** a page links to a stored frame whose time detection no longer keeps, and the owner re-detects the video
- **THEN** that frame and its page stay, and the job names it

#### Scenario: An unchanged video is left alone

- **WHEN** the owner re-detects a video whose stored frames carry `frame_clock: file` and whose detected frame times equal its stored frame times
- **THEN** the job reports `unchanged`, and no file, page or vector changes

#### Scenario: A frame whose picture is gone is replaced

- **WHEN** one stored frame's page remains and its JPEG is missing, and the owner re-detects the video at unchanged settings, with or without a media store
- **THEN** that time gains a new frame with its JPEG, the page without a JPEG moves to the trash, and the job does not report `unchanged`

#### Scenario: A trashed frame keeps one name

- **WHEN** re-detection moves an unmatched frame whose JPEG the media store does not hold to the trash
- **THEN** its JPEG and its page take one name there, with the page in the JPEG's companion slot
- **AND** a frame whose JPEG was evicted is fetched before the vault boundary is held, so a slow media store does not delay a foreground save

#### Scenario: A frame stored before the marker is replaced

- **WHEN** a video's stored frames lack `frame_clock: file`, and the owner re-detects it at unchanged settings
- **THEN** each detected scene gets a new frame under an index above the highest stored index, with its own text and vector
- **AND** only then each old frame and its page move to the trash, except a frame that a page links to, which the job names
- **AND** where a linked old frame and its new frame share a time, a video hit attaches the new frame

#### Scenario: A busy vault delays the job

- **WHEN** the job cannot take the vault boundary
- **THEN** the stored frames stay, and the job runs again later instead of reporting done

#### Scenario: An interrupted job runs again

- **WHEN** media jobs run in process mode and the service stops after the job committed some added frames
- **THEN** the job returns to the queue, keeps those frames, adds the rest and then trashes the unmatched frames

#### Scenario: A stopped replacement is finished

- **WHEN** some stored frames name earlier bytes of the video, and the owner re-detects it in store mode
- **THEN** the job removes those frames in holds of at most 40, writes the frames for the current bytes, and reports `replaced`

#### Scenario: An exact-v4 vault refuses

- **WHEN** the owner re-detects a video on an exact-v4 vault
- **THEN** the operation refuses with its reason, queues nothing, and the stored frames stay

#### Scenario: Scene frames off refuses

- **WHEN** the owner re-detects a video while scene frames or picture search are off
- **THEN** the operation refuses with its reason and queues nothing

### Requirement: Every Re-Detection Request Reaches A Job

A `redetect-scenes` request SHALL reach a job that a worker claims. The operation SHALL return a failed or blocked row to pending unless `retry` leaves it, and its reply SHALL name the stages that run again. A settled job or a start SHALL return a waiting request's failed row to pending once per request and SHALL leave a blocked row as it is. A job SHALL end only the request it read; a later one SHALL run after it. The operation SHALL refuse while the governance store cannot be read.

#### Scenario: A video whose job ended

- **WHEN** a video's job row is failed or blocked, and the owner re-detects the video
- **THEN** the row returns to pending with its picture stage, and the reply reports it pending
- **AND** when the row held a failed transcription, the reply says that the transcription runs again too

#### Scenario: A request made while the job runs

- **WHEN** the owner re-detects a video again while its re-detection job runs
- **THEN** `status` reports the request queued after that job, and the worker queues the video again

#### Scenario: A request made while a job with more stages runs

- **WHEN** the owner re-detects a video while a job of that video with a transcription stage runs, and that job completes or fails
- **THEN** the worker queues the video's picture stage again, and the re-detection finishes

#### Scenario: A start after the job failed

- **WHEN** a re-detection request waits, and the video's job row failed after the request merged into it
- **THEN** the next start returns that row to pending, and a worker claims its picture stage

#### Scenario: A start leaves a crashed job blocked

- **WHEN** a re-detection request waits on a job row that crashes in its media process until it is blocked, and the service starts again
- **THEN** the row stays blocked with its crash count, and `status` reports the request waiting with the row's next step

#### Scenario: An unreadable governance store refuses

- **WHEN** the owner re-detects a video while the vault's governance store cannot be read
- **THEN** the operation refuses with a reason that names the store, queues nothing, and the stored frames stay

### Requirement: A Re-Detection That Cannot Finish Says Why

A re-detection job that cannot finish for a reason other than a busy vault or changed video bytes SHALL end its request as `failed` with its reason, which `status` reports, and SHALL keep the verdict "needs re-detection". A new request or new video bytes SHALL clear the failure, and the startup scan SHALL NOT queue a failed request again. A video that leaves its path SHALL take its request with it.

#### Scenario: A failed commit removes nothing

- **WHEN** a batch of added frames fails to commit
- **THEN** every stored frame stays, and `status` reports the request `failed` with its reason instead of done

#### Scenario: A failed re-detection keeps the verdict

- **WHEN** a video has the verdict "needs re-detection", and its re-detection fails
- **THEN** `status` still reports the verdict with the failure

#### Scenario: A video that cannot be decoded ends its request

- **WHEN** the owner re-detects a video whose pictures cannot be read
- **THEN** `status` reports the request `failed` with its reason, and the startup scan does not queue it again
- **AND** a new request queues it again

#### Scenario: A frame that cannot move stays

- **WHEN** the vault refuses to move one unmatched frame to the trash
- **THEN** the job moves the other unmatched frames, and `status` reports the request `failed` with the frame that stayed

#### Scenario: A deleted video takes its request with it

- **WHEN** the owner deletes a video whose re-detection waits
- **THEN** `status` no longer counts the request

### Requirement: Status Says Whether A Job Will Run A Request

`status` SHALL derive a re-detection request's state when it reads it, and nothing SHALL write the queue only to make that state true. It SHALL report `queued` only while a worker will run the picture stage. Otherwise it SHALL report `waiting` with the job row's error and next step, as `status` names them for the job. The operation's reply, each batch row and the vault summary SHALL say the same.

#### Scenario: A request on a job that stopped waits

- **WHEN** a re-detection request's job row failed, crashed until blocked, ran over budget, is a stopped reprocess or is a batch write that needs reconciliation
- **THEN** `status` reports the request `waiting` with the row's error and next step, and the vault summary counts it waiting, not queued

#### Scenario: A request that a worker will run is queued

- **WHEN** the request's job row is pending or running with its picture stage, is pending with other stages before the worker queues it once more, or waits for memory
- **THEN** `status` reports the request `queued`

#### Scenario: A request without a job row waits

- **WHEN** no job row of the video carries a waiting request
- **THEN** `status` reports it `waiting`, and its next step is to ask for re-detection again

#### Scenario: The reply says that the request waits

- **WHEN** the owner re-detects a video whose job row `retry` leaves, for one path or in a batch
- **THEN** the reply's first sentence says that the re-detection waits, with the row's error and the step that clears it, and the request stays stored
- **AND** a batch reply counts as queued only the videos that a job will run, and each waiting row has the outcome `waiting`

#### Scenario: A job that keeps failing waits

- **WHEN** a waiting request's job fails again after its one return to pending
- **THEN** the row stays failed, `status` reports the request `waiting` with that error, and the job does not run a third time
