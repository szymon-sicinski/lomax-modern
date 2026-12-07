# CD-audio music (FL54)

`play --music-track N` loops one CD-audio track from the user's own cue/bin disc
image. Nothing from the disc is stored in this repository; the image is opened
read-only and the data track is never read. Which track belongs to which level is
**not** claimed here.

## Cue addressing

`INDEX 01 MM:SS:FF` is a sector offset into the `.bin` as written
(`MM*60*75 + SS*75 + FF`, 2,352 bytes per sector). `PREGAP` is virtual silence
that is not in the file, so it is not added; `INDEX 00` is ignored. A track runs
to the next track's `INDEX 01`, the last one to the end of the file
(`src/lomax_modern/cdaudio.py`). Supported: one `BINARY` file with 2,352-byte
sectors.

Checked on one retail disc image [measured, FL54; "quiet" = a sector with every
sample below 64]: for tracks 03–25, 0–9 quiet sectors follow `INDEX 01` and
159–302 precede it, so the offsets fall in the gaps between tracks. The last
track ends at the end of the file. Track 26 is quiet over its whole length, so
`--music-track 26` is audibly silent on that image.

## Sharing the mixer with the sound effects

- One SDL2_mixer device: 44,100 Hz, S16LSB, stereo, 512-sample buffer.
- Channels 0–15 are the effect voices; channel 16 is music. The 16 voices and the
  8/4 mixed-voice limit are unchanged.
- Music is the CD PCM, already in the device format: `Mix_QuickLoad_RAW`, no
  conversion. If the device offers another rate or channel count, it is reopened
  with `Mix_OpenAudioDevice(..., allowed_changes=0)` so SDL converts the output.
- Effects (22,050 Hz mono) are converted once, by `Mix_LoadWAV_RW` at load.

## Cost

- CPU: no per-frame resampling in Python; per output buffer SDL_mixer mixes one
  more channel [derived from the design, not measured].
- Memory: the whole track is held while it plays, 176,400 bytes per second of
  audio [derived], about 10 MB per minute. A converted effect takes four times
  its file's PCM size [derived: twice the rate, twice the channels].
- Startup: the track is read once, when `play` starts.
