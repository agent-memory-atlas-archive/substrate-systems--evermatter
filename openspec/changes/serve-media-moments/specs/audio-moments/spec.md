## ADDED Requirements

### Requirement: An Audio Read Returns A Bounded Range

`read_media(media="audio", path, start_sec, end_sec)` SHALL read a range of an audio file or of a video's first audio track. A missing `start_sec` SHALL read from 0, and a missing `end_sec` SHALL read to 60 seconds after the start. A range longer than 60 seconds SHALL be cut to its first 60 seconds, and a range past the end SHALL be cut at the end. The reply SHALL report the requested and the effective range.

#### Scenario: A passage under discussion

- **WHEN** a client asks for `start_sec` 600 and `end_sec` 630 of a recording
- **THEN** the effective range lies within one second of 600 to 630 seconds

#### Scenario: A range above the cap

- **WHEN** a client asks for `start_sec` 0 and `end_sec` 300
- **THEN** the read covers the first 60 seconds and reports the effective range

#### Scenario: A file with no audio

- **WHEN** a client asks for audio from a video without an audio track
- **THEN** the call fails with `NO_AUDIO_TRACK`

### Requirement: The Audio Read Applies The Video Read's Checks

The audio read SHALL apply the vault confinement, access and release checks of the video read of the same file. A file whose extraction kind is not `audio` or `video` SHALL fail with `NOT_AUDIO`. Invalid ranges SHALL fail with `BAD_RANGE`. A caller who cannot read the file's original SHALL get no audio.

#### Scenario: A page instead of a recording

- **WHEN** a client asks for audio from a Markdown page
- **THEN** the call fails with `NOT_AUDIO`

#### Scenario: A withheld original

- **WHEN** a caller whose access does not cover a file's original asks for its audio
- **THEN** the call refuses as the video read of that file would, and returns no audio or measurement

### Requirement: An Audio Read Never Restores An Evicted Original Inside The Request

The audio read and the fetch of its excerpt SHALL pass the request deadline to `media_store.open_original`. When the original is evicted, they SHALL queue the background restore job and answer `MEDIA_RESTORING` in 2 seconds or less, with the job and the estimate that the video read gives. A second read during the restore SHALL never get `STORE_BUSY`.

#### Scenario: An evicted recording

- **WHEN** a client asks for audio from a recording whose original is evicted
- **THEN** the call answers `MEDIA_RESTORING` in 2 seconds or less, names the call to retry, and names the restore job

### Requirement: The Audio Read Returns A Spectrogram

The audio read SHALL return one PNG spectrogram of the effective range. It SHALL have a linear frequency axis from 0 to the Nyquist frequency, time across, level in dBFS on a fixed scale, and labelled axes in kHz and seconds. Its longest edge SHALL be at most 1,024 pixels.

#### Scenario: An agent that cannot hear

- **WHEN** an agent in a chat app asks for the high-frequency content of a passage
- **THEN** the reply carries a spectrogram image whose frequency axis reaches the file's Nyquist frequency

### Requirement: The Audio Read Returns Band Energies And Levels

The audio read SHALL return the RMS level in dBFS of each one-third-octave band, for each channel, over the effective range. The bands SHALL use the base-10 nominal centres of IEC 61260-1 from 20 Hz to 20 kHz, cut at the Nyquist frequency. The read SHALL also return each channel's peak and RMS level. It SHALL name no instrument, genre or quality grade.

#### Scenario: A file sampled at 32 kHz

- **WHEN** a client reads a range of a file sampled at 32 kHz
- **THEN** the band energies stop at the last band below 16 kHz

### Requirement: The Audio Read States Whether Its Codec Is Lossy

The audio read SHALL name the codec, the sample rate and the channel count. It SHALL report `lossy` as `true`, `false` or `unknown` from the decoder's codec descriptor. When `lossy` is `true`, the reply SHALL state that the measurement cannot settle what the recording held near its band edge. When it is `false`, the reply SHALL state that a lossless file can still hold audio that was lossy earlier.

#### Scenario: A video's compressed soundtrack

- **WHEN** a client reads the audio of a video whose soundtrack uses a lossy codec
- **THEN** the reply reports `lossy: true` and states that the measurement cannot settle content near the band edge

### Requirement: The Excerpt Uses The Existing Download Handle

The audio read SHALL hand the excerpt back through the authenticated download handle that `download_files` returns, with no new handle shape and no second download route. The read SHALL mint the handle's grant only for its effective range. The read SHALL file nothing in the vault.

#### Scenario: A person wants to hear the passage

- **WHEN** an agent asks for audio from 600 to 630 seconds
- **THEN** the reply carries a download handle whose fetch returns FLAC of the effective range
- **AND** no new page or file appears in the vault

#### Scenario: A grant cannot reach past the cap

- **WHEN** the audio read mints a grant for an excerpt
- **THEN** the grant's range is the read's effective range, at most 60 seconds

### Requirement: The Download Grant Takes An Optional Time Range

The download handle's signed grant SHALL gain one optional range field: a time range of the named original. A fetch of a grant with a range SHALL decode that range and stream it as FLAC. A grant with no range field names the whole original. The signed-grant check SHALL accept the range field and SHALL keep refusing any other key that it does not expect.

#### Scenario: A whole-original download after this change

- **WHEN** a client calls `download_files` for a stored original
- **THEN** the handle's grant holds no range field, and its fetch returns the whole original as before

#### Scenario: A grant with an unexpected key

- **WHEN** a fetch presents a validly signed grant that holds a key the check does not expect
- **THEN** the service refuses the grant, as it does today

### Requirement: An Audio Hit Opens At Its Moment

An audio search hit SHALL get a `read_media` audio move. When the hit carries `transcript_match_at`, the move SHALL hold a window of 15 seconds each side of that time, starting no earlier than 0, by the same rule as a video hit. A hit without a matched time SHALL keep the call without a range.

#### Scenario: A matched line in a podcast episode

- **WHEN** a search returns an audio hit with `transcript_match_at` 12:30
- **THEN** the next action calls `read_media` for audio with `start_sec` 735 and `end_sec` 765

### Requirement: Audio Reads Soft-Fail Without Media Dependencies

Without the media extra, the audio read SHALL fail with `AUDIO_DEPS_MISSING` and name the missing package. The video and image reads SHALL be unchanged. The audio read SHALL be served on a Cloud cell only when its engine selection includes it.

#### Scenario: A lean install

- **WHEN** a client asks for audio on a server installed without the media extra
- **THEN** the call fails with `AUDIO_DEPS_MISSING` naming the missing package
