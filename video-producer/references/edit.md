# The edit: frames, captions, graphics, sound

## Frame grid
The delivery defaults to 1080x1920 at 30 fps (from the plan's brief). Every tool works in frames of that grid.
Clips at 24 or 30 fps are normalised by duplicating frames, never by interpolating.

## timeline.py (cut around the voice)
- Each voice piece keeps its natural length. Pieces start at their `target_s` when the gap rules allow (min 0.2 s,
  max 0.9 s between pieces, or `max_gap_s` per piece), and the search shifts them inside those limits to keep
  every shot ≥ 20 frames.
- A cut is placed in the silence before a word (`starts_at.word`), at a piece start or end (`at`), after another
  shot (`after_shot`), or at a time (`at_s`).
- Each shot reports the seconds its clip needs, with 12 frames of handle on each side. Generate clips at least
  that long, or accept less handle.
- With native-voice clips (no TTS), get the word times from the clip itself:
  `speech_check.py clip.mp4 --text "…" --words-out words_SH03.json`. Turn them into a words.json entry whose
  file is the clip, and play the audio through `mix.py --native`.

## edl.json
```json
{"SH01": {"clip": "clips/SH01.mp4", "in": 0.4},
 "SH02": {"clip": "clips/SH02.mp4", "in": 1.2, "on_twos": true},
 "SH03": {"image": "gfx/map.png", "kenburns": [1.0, 1.06]},
 "SH04": {"clip": "clips/SH04.mp4", "in": 0.0, "out": 2.4}}
```
`out` speeds a range up or down to fill the shot. Keep it within 0.8–1.25x for live action.

## Captions (captions.py)
- One group = one short phrase (≤ 22 characters by default). It never mixes two sentences. The spoken word is
  highlighted; keywords (plan `captions.keywords`) take the accent colour.
- Position: centred at 70 % of the height. If a face is under it (faces.json from `face_tools.py boxes`), the
  group moves to 22 %. The safe zone is x 6–88 % and y 12–80 % (the platform UI covers the rest).
- Recreations: a shot with `label` shows it small at the top-left for the whole shot.
- `--font` picks a family known to fontconfig. Inter is preferred; DejaVu Sans is the fallback. The boxes are
  measured with the same font file.

## Graphics (overlay.py)
- PNG/JPG with transparency for logos and product shots; pre-rendered alpha video (ProRes 4444 or PNG MOV) for
  animated graphics made in code (HTML, Remotion, manim, matplotlib). Each one has a box `[x0, y0, x1, y1]` and
  is scaled to fit inside it.
- End card: the logo + benefit + CTA in the safe zone, at least 1.5 s on screen.
- Maps and numbers for factual videos are code graphics: exact names, sources in the caption or the end card.

## Web motion layer (motion/motion_render.js)
Shots with technique `motion` are colour plates in the EDL (`{"color": "#0B0C10"}`), so the cut stays frame-exact
while the picture comes from `motion.json` (see `motion.md`). The overlay (with alpha) is composited over the whole
base in one pass, so a scene can also sit on top of a generated clip (a headline over a face shot). Render
`--check --stills` first and look at the stills; then `--composite`. Its `.cues.json` → `cues_to_sfx.py` → `mix.py
--sfx`. When the motion layer draws the captions, don't burn `captions.py` captions on top.

## Sound (mix.py, master.py)
- Voice at 0 dB relative. Music around −8 to −12 dB, ducked by about 9 dB under the voice (attack 80 ms,
  release 350 ms, with look-ahead). SFX placed by shot with their own gain.
- Music from the provider (`elevenlabs_music_v2_5`, instrumental, the video's length; "no fade-out" when the edit
  needs a hard end), from a library with a licence, or from the user.
- `master.py` normalises the mix in two passes to −14 LUFS with a −1.5 dBTP ceiling, encodes AAC 256k and
  **measures the delivered file**, correcting once if it misses by more than 0.5 LU.

## Delivery set
`final.mp4` (H.264 + AAC, faststart), `REPORT.md`, `qc_final/contact_final.jpg`, and, when asked, an SRT built
from timeline.json words and the stems (`audio/voice.wav`, `music.wav`, `sfx.wav`) for later re-mixing.
