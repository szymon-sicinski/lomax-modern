# CD-audio music (FL54, FL57)

`play` loops each level's CD-audio track from the user's own cue/bin disc image.
Nothing from the disc is stored in this repository; the image is opened read-only
and the data track is never read.

## Which track, and when (FL57)

The rules are `docs/file-formats.md` §2.34; the code is `MusicDirector` in
`src/lomax_modern/music.py`.

- The cue is `p1` of the playfield plane's `Music` placement; disc track =
  `p1 + 1`. `p1 <= 0`, no placement or flag `0x2000` = no request.
  `cdinfo --levels` prints the table decoded from your worlds.
- Requested at level build and again on every rebuild; the same cue is a no-op.
- `--music-track N` replaces every cue; `--no-music` disables; no image found
  prints one `music: disabled (...)` line.
- Volume: `--music-volume` (0..128) scaled by the original's aux curve
  (`mixer_volume`); that the aux device is linear in its control is [H].
- Fades per 60 Hz tick: the jingle duck, the 64-tick exit fade, the restore 4
  ticks after a build.
- `P` and focus loss pause the music (`Mix_Pause`), not the simulation. A sim
  pause is out of scope, and so is ignoring `P` during transitions.

Differences and gaps:

- The engine has no banners, so jingle fades start from its events. The exit fade
  starts when the original's transition counter becomes -64 (tick `F + 30` of the
  94-tick exit run, `file-formats.md` §2.38.b/g; first byte 0 at `CD-Volume` 100,
  then 252, 248 ...). An `Exit` plays no jingle (corrected by S0-02, §2.38); only
  the `Finish` lift's banner will play `LEVELEND` (S0-10). A level without a next
  sub-level keeps the old trigger (the level-complete flag).
- `WORLDEND` is never requested.
- Title screen (`play`, before the map): it stops what plays, holds 240 ticks of
  silence, then requests cue 20 (`TITLES`, disc track 21) once, which loops, and
  stops it on leaving. The ticks do not run behind the quit / erase question, and
  a key that skips the scene does not shorten them. It is not faded with the
  64-tick exit dissolve, unlike the original: it stops when the dissolve ends.
  When the title comes back after the last section, the silence and the cue start
  again. Focus loss pauses it; `P` is just "any key" there. With no disc image the
  title is silent. Tests: `tests/unit/test_titlescreen.py` (cue at tick 240, stop
  on every way out, no disc), `tests/unit/test_cli_play_title.py` (`play` hands the
  title its director). Not proven: nobody has listened to it on a real sound card.
- Not wired: credits, the ending's music (cue 21, `file-formats.md` §2.70.f), the
  attract demos, the continue screen, the pause while the weapon wheel is open in
  a bonus level (`file-formats.md` §2.67.f), ambience loops.
- No caller in `play` or elsewhere in `src` (unit-tested only):
  `MusicDirector.load_section`, `MusicDirector.set_enabled`,
  `MusicDirector.notify` and `open_music()` (`play` uses `open_director`).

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
- The jingles (`LEVELEND`, `GAMEOVER`) use the same effect voice pool as the
  sound effects. Requested while the mixed-voice limit (`--4channels` = 4) is
  full, a jingle starts muted (volume 0) and stays so until enough older voices
  end; with all 16 voices busy it is dropped. The music ducks either way.
  Documented, not changed.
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
- Reads: a track is read once each time its cue starts.
