# motion.json: web motion graphics on the voice timeline

The motion layer is drawn in code (HTML/CSS in headless Chromium), one frame at a time, so every text, number,
document, chart and caption is exact, on brand, and lands on the frame where the voice says its word. Generated
video is used only where a real-looking moment adds something (a dashboard at night, a face, a place). The rest
costs 0 credits.

Render: `node scripts/motion/motion_render.js motion.json --timeline timeline.json [--check | --composite picture.mp4 --base base.mp4]`.
Fonts (OFL) are bundled in `assets/fonts/`; a project adds its own in `fonts`.
Needs node 18+ and the `playwright` package with a Chromium it can launch (`python3 scripts/doctor.py --need motion`
checks it; `PW_CHROMIUM=/path/to/chrome` points it at another binary). About 10 frames/s on 3 workers: a 40 s reel
renders in about 2 minutes.

## File layout
```json
{
 "version": 1,
 "theme": {"preset": "viral", "accent": "#FFD21F", "fonts": {"display": "Anton", "body": "Barlow Condensed", "caption": "Oswald", "ui": "Inter"}},
 "fonts": [{"family": "Brand Sans", "src": "fonts/BrandSans-Bold.woff2", "weight": 700}],
 "captions": {"y": 0.70, "w": 0.72, "max_lines": 2, "mode": "accumulate", "style": {"size": 62}, "keywords": ["calor"]},
 "global_layers": [ …layers shown over every scene (a "Recreación" label, a brand bug)… ],
 "scenes": [
  {"id": "S1", "shot": "SH01" | "shots": ["SH01", "SH02"] | "from": ANCHOR, "to": ANCHOR,
   "bg": {"type": "night_city", "grain": 0.05},     // omit or "none" when a generated clip is underneath
   "enter": "cut", "exit": "cut", "camera": {"zoom": [1.0, 1.04]},
   "captions": true, "captions_y": 0.76,             // optional per-scene override
   "layers": [ … ]}
 ]
}
```
Files a spec points to (`src` of images, svg and scripts) are relative to motion.json.
Coordinates are fractions of the frame: `x` 0 = left, 1 = right, `y` 0 = top, 1 = bottom. `w` is a width as a
fraction of the frame width. Sizes in px are for a 1080-wide frame.

## Time anchors (`at`, `until`, `from`, `to`, `keys[].at`, `punch`, `press_at`)
| Form | Meaning |
|---|---|
| `1.2` | seconds after the scene starts |
| `"start"`, `"end"` | the scene's start or end |
| `"dos cosas"` or `{"say": "…"}` | the moment the voice starts that phrase (searched from the scene start) |
| `{"say": "…", "end": true, "offset": 0.1}` | when it finishes saying it, plus 0.1 s |
| `{"say": "…", "piece": "P08", "n": 2}` | the 2nd occurrence inside piece P08 |
| `{"shot": "SH03"}`, `{"shot": "SH03", "end": true}` | a cut in the timeline |
| `{"layer": "cert", "end": true}` | when another (earlier) layer ends |
| `{"t": 12.5}` | absolute seconds |
A phrase that the voice does not say is an ERROR (the render stops). A layer whose entrance falls outside its
scene gets a warning: the anchor matched another occurrence.
**Anchor to the first mention, not to the last word before a cut.** A layer anchored to the line's final word
lives a few tenths of a second before the scene ends (the QC warns: not readable). Use the word that names it
first, or the start of the line ("¿Tu celular…" for a "5 %" tag), and let the stressed word be a `punch`.

## Layers (all share these keys)
`id`, `type`, `x`, `y`, `anchor` (center, left, right, top, bottom, top-left…), `at`, `until`, `hold` (max
seconds), `in`, `out`, `scale`, `rot`, `opacity`, `keys`, `loop`, `punch`, `sfx`, `overlap_ok`.

| type | What it is | Main keys |
|---|---|---|
| `text` | headline, kicker, note, label, tag | `text` (markup below), `style` (headline, title, number, kicker, note, body, label, tag), `size`, `color`, `w`, `align`, `font`, `weight`, `stroke` |
| `number` | counter or scramble | `value` + `from` + `format` {prefix, suffix, sep, dec} (counts up) · or `text` "¿??.???" with `in: "scramble"` · `unit` ("km") · `count_dur` |
| `card` | document / record (simulated) | `header` {small, title}, `stripe`, `rows` [{k, v} or {k, redact}], `section`, `box` {h}, `watermark`, `theme` paper/dark, `w`, `glow` |
| `stamp` | rubber stamp that slams in | `text` ("Line 1\|Line 2"), `size`, `color` (danger), `rot` (-8) |
| `pill` | icon + title + subtitle row | `icon`, `icon_bg`, `icon_color`, `title`, `title_size`, `sub`, `w` |
| `badge` | letter in a square (A / B) | `text`, `size`, `bg`, `color` |
| `icon` | built-in vector: `car` (side view) and document, alert, check, cross, chat, pin, clock, money, key, phone, search, lock, shield, user, heart, star, calendar, arrow_right, arrow_down, speedometer | `name`, `w`, `color` |
| `svg` | **your own drawing**, whose parts move on the voice (a tank that fills, a chip that splits, a road that draws itself) | `svg` (markup) or `src` (.svg file), `w`, `tracks`, `shadow` · see "Drawn art" |
| `script` | **your own code** drawing every frame (canvas or DOM): particles, flows, a black box, a growing document | `src` (.js file) or `code`, `w`, `h`, `marks`, `params` · see "Drawn art" |
| `image` | PNG/JPG/SVG (logo, product) | `src` (relative to motion.json), `w`, `h`, `fit`, `radius`, `shadow` |
| `brackets` | focus corners around a box | `box` [x0, y0, x1, y1], `color`, `thick`, `len`, `pulse` |
| `line` | arrow that draws itself | `from` [x, y], `to` [x, y], `color`, `width`, `arrow`, `draw_dur` |
| `bars` | horizontal bar chart that grows | `items` [{label, value, color}], `max`, `format`, `w` |
| `form` | input fields that type themselves + button | `fields` [{label, value, at}], `button`, `press_at`, `title`, `cps` |
| `comment` | chat or social comment bubble that types (a slow or fast AI reply) | `name`, `text`, `avatar`, `cps`, `delay`, `theme` (light, dark), `text_size`, `name_size`, `caret` |
| `scrim` | darkening for legibility over video | `where` (top, bottom, both, full), `strength` |
| `group` | moves several layers together (zoom a document out, push a set aside) | `children`, `origin` [x, y]; keys use `dx`, `dy`, `scale` |

Text markup: `*accent*` (yellow), `~danger~` (red), `^muted^`, `|` = line break.

## Palette
`theme.preset` sets the whole palette; any key can still be overridden (`accent`, `danger`, `ok`, `text`, `muted`,
`ink` = background, `panel` = cards and pills, `line` = grid, `spot` = light of the spot background, `label`).
| preset | Look | Fits |
|---|---|---|
| `viral` (default) | yellow + white on near-black | anything; the safe choice when the user names no style |
| `neon` | cyan + pink on deep indigo | AI, tech, gaming, night |
| `blueprint` | amber on engineering blue | how things work, hardware, engineering |
| `ember` | orange on warm brown-black | money, food, history, editorial stories |
| `acid` | lime on black | hype, launches, sport, youth |
Take the palette from the user's words or brand (their colours go in `accent` and `ink`). With no style given, use
`viral`. Every preset keeps a dark ground, so white captions stay readable. Drawings use the same palette through
`{accent}`-style tokens (below), so changing the preset recolours the whole reel.

## Drawn art: `svg` and `script`
The built-in pieces (text, pill, card, icon) are a fallback, not the style. Most information beats look better as a
small drawing of the thing itself, doing what the line says: a memory that fills up, tokens entering a black box, a
contract that grows clause by clause. That drawing is written here, for this reel.

**`svg`**: inline markup (or a `.svg` file next to motion.json) plus `tracks`, which animate its parts.
- Colour tokens in the markup: `{accent}`, `{danger}`, `{ok}`, `{text}`, `{muted}`, `{ink}`, `{panel}`, `{line}`.
- Give the moving parts an `id` or a `class`; a moved part must not carry its own `transform` attribute (wrap it in a `<g>`).
- A track: `{"sel": "#fill", "at": ANCHOR, "dur": 0.8, "ease": "outCubic", "from": {…}, "to": {…}, "stagger": 0.08,
  "origin": "bottom", "loop": {…}, "until": ANCHOR, "format": {…}, "sfx": "pop"}`.
  - `to` keys: `opacity`; `fill`, `stroke`, `stop-color` (colours blend, theme names allowed); `draw` (0–1: a line,
    path or outline drawing itself); `tx`, `ty`, `rot`, `scale`, `sx`, `sy` (in svg units, about `origin`);
    `count` (the number in a `<text>`, with `format` {prefix, suffix, sep, dec}); `text` (swaps the words); and
    any numeric attribute (`height`, `y`, `r`, `cx`, `width`, `x2`…). A path `d` or `points` morphs when both
    shapes have the same number of points.
  - `from` sets the start; without it a part starts as drawn. A part that must appear later starts hidden:
    `"from": {"opacity": 0}` or `"from": {"draw": 0}`.
  - Tracks on the same part run one after another (each starts from where the last ended), so one part can fill,
    then turn red, then shake.
  - `sel` may match several parts: `stagger` delays each one; a list in `to` gives each part its own value
    (`"to": {"height": [120, 300, 80]}`).
  - `loop`: `{"period": 1.2, "rot": 360}` spins, `"scale": 0.05` pulses, `"ty": 6` floats, `"opacity": 0.6` blinks,
    `"dash": 40` makes a dashed line flow; `phase` offsets each matched part.
```json
{"id": "vram", "type": "svg", "w": 0.5, "y": 0.42, "src": "art/vram.svg", "tracks": [
  {"sel": "#level", "at": {"say": "dieciséis bits"}, "dur": 1.0, "to": {"y": 60, "height": 380}},
  {"sel": "#pct", "at": {"say": "dieciséis bits"}, "dur": 1.0, "to": {"count": 96}, "format": {"suffix": " %"}},
  {"sel": "#level", "at": {"say": "cuatro bits"}, "dur": 0.8, "ease": "outBack", "to": {"y": 330, "height": 110, "fill": "ok"}},
  {"sel": ".chunk", "at": {"say": "cuatro bits"}, "stagger": 0.06, "from": {"scale": 1}, "to": {"scale": 0.25}}]}
```

**`script`**: free code for what a drawing with tracks cannot do (many moving pieces, physics-like flows, canvas
effects). The file defines `frame(t, root, api)` and may define `build(root, api)`. `root` is a box `w` × `h` of
the frame. `t` counts seconds from the layer's start. The function draws the whole picture for that `t`, so any
frame can be rendered alone: no timers, no `Math.random` (use `api.rng(seed)`), no `Date` (they are ERRORs).
`api`: `W`, `H` (px of the box), `theme`, `color("accent")`, `font("display")`, `params` (the layer's `params`),
`at` (each `marks` anchor converted to the layer's own seconds), `p(t, start, dur, ease)` (eased 0–1 progress;
`start` is seconds or a mark name), `ease`, `lerp`, `clamp`, `rng(seed)`, `esc`, `themed`, `cue(kind, t, dur)` (a sound cue).
```js
// black box: tokens go in on the left, the box lights up on the mark "check"
let cx;
function build(root, api) { const c = document.createElement('canvas'); c.width = api.W; c.height = api.H; root.appendChild(c); cx = c.getContext('2d'); }
function frame(t, root, api) {
  cx.clearRect(0, 0, api.W, api.H);
  const lit = api.p(t, 'check', 0.4, 'outBack');
  cx.strokeStyle = api.color(lit > 0.5 ? 'ok' : 'accent'); cx.lineWidth = 6;
  cx.strokeRect(api.W * 0.33, api.H * 0.2, api.W * 0.34, api.H * 0.6);
  for (let i = 0; i < 8; i++) { const x = ((t * 300 + i * 90) % (api.W * 0.4)); cx.fillStyle = api.color('accent'); cx.fillRect(x, api.H * 0.47, 28, 18); }
}
```
Text inside a drawing is a short label (one to three words). The headline stays a `text` layer, which the QC can read and place.

## Draw the idea: pick each scene's mechanism
Before choosing layers, answer for every web scene: **what thing is this line about, and what change shows it?**
Then make that change happen on screen, on the word. Some mechanisms (starting points, never a template):
| The line is about… | Show it as… |
|---|---|
| capacity, memory, size, compression (quantization) | a container that fills or empties, blocks that shrink or pack tighter |
| a process you cannot see (a model, an algorithm) | a black box: inputs flow in, something changes, a result comes out |
| speed, waiting, throughput | things moving along a track at two speeds, a queue that clears, a progress line |
| guess and verify (speculative decoding, drafts) | a fast sketch laid down, then a slower check that stamps or rejects each piece |
| a document, contract, purchase | the paper itself, built line by line, a signature drawing itself, a field circled |
| a comparison | the two things side by side, one growing, the other dimming; a balance that tips |
| a quantity people cannot picture | many small units filling a shape (one dot = 1,000) |
| steps or a route | a path that draws itself between stops, each stop lighting on its word |
| a structure (layers, parts, a network) | it assembles piece by piece, then one part highlights |
| a risk, a failure | the object cracks, overheats (colour to danger, shake), a warning light blinks |
| a car, a phone, a product | the object drawn simply (svg), with the talked-about part moving or glowing |
Rules for variety:
- At least one scene in three draws its idea (`svg` or `script`). Pills and cards are for real lists and real
  documents, not for every point.
- No two consecutive web scenes are built the same way (`plan_check.py` warns at three).
- Each drawing gets one clear move per sentence; the drawing carries the idea, the caption carries the words.
- Keep the drawing simple and bold (flat shapes, 2–3 colours from the palette, thick strokes): it is read in one
  second on a phone.

## Animation
- `in`: pop (default for text), rise, drop, fade, zoom, zoom_out, blur, slam (with impact shake), slide_left,
  slide_right, slide_up, wipe, wipe_up, build (cards), words (word by word; `{"type": "words", "stagger": 0.08}`
  or `"sync": true` = each word when the voice says it), type (typewriter, `cps`), count, scramble, draw.
  Override duration and easing: `{"type": "pop", "dur": 0.5, "ease": "outBack"}`.
- `out`: none (default: hard cut with the scene), fade, pop, fall, rise, zoom, blur, wipe, slide_left, slide_right.
- `keys`: `[{"at": ANCHOR, "dur": 0.6, "ease": "inOutCubic", "scale": 0.5, "dy": -0.1, "opacity": 0.35}]`
  (data that zooms in and out, a document that moves aside, the losing option that dims).
- `loop`: pulse, float, drift. `punch`: anchors where the layer bumps (+9 % for 0.24 s) on a stressed word.
- Scene `enter` / `exit`: cut, zoom, whip_left, whip_right, slide_up, flash, blur, fade. `camera.zoom`: slow push.
- Backgrounds: solid, gradient, spot, grid, night_city, bokeh, image (with `kenburns`, `dim`), none; plus
  `grain` and `vignette`.

## Captions
Built from the real word timings. `mode: accumulate` shows each word when it is said; the word being said takes
the accent colour, `keywords` keep it. Groups never mix two sentences or two voice pieces. Each group is placed at
`y`, or at the first free height in `y_options` (default 0.70, 0.76, 0.62, 0.30, 0.22) so it never covers
another element. A scene can switch them off (`"captions": false`) when its headline already says the line.
Over generated shots, pass the face boxes (`face_tools.py boxes base.mp4 --out faces.json`, then
`motion_render.js … --faces faces.json`): a face is an obstacle like any layer, so the caption moves above or below
it. Two-line captions need `captions_y` ≤ 0.78 to stay inside the safe zone (y ≤ 0.845).

## Sound cues
The renderer writes `*.cues.json`: whoosh (slides, zooms, scene whips), pop (big entrances, punches), impact
(slam, flash), type, count, ding, lock (brackets), click (button). `scripts/cues_to_sfx.py` turns them into
mix.py SFX with a per-kind file and gain, merging cues closer than 0.12 s and keeping at most 3 per second.
`"sfx": false` on a layer silences it; `"sfx": "impact"` forces a kind.

## QC (`--check`, also run before every render)
| Check | Result |
|---|---|
| Anchor not spoken, missing image or font, unknown type / icon / animation / preset | ERROR |
| An svg track that matches nothing, a moved part with its own `transform`, `draw` on a non-shape | ERROR |
| A script that does not compile, has no `frame`, throws, or uses `Math.random` / `Date` | ERROR |
| Text outside the safe zone (x 0.05–0.95, y 0.085–0.845) for ≥ 0.3 s once settled | ERROR |
| A scene transition leaves part of the screen empty (a whip or slide that moves the picture out) for ≥ 0.4 s | ERROR (≥ 0.2 s: warning) |
| Two texts overlap, or a caption covers any element, for ≥ 0.2 s (`overlap_ok` to allow, e.g. a stamp on its card) | ERROR |
| Text under the right-hand buttons (x > 0.885, y > 0.42) | warning |
| A text on screen for less than max(0.8, 0.35 + 0.2 × words) s (fix: anchor to an earlier word) | warning |
| More than 18 words of graphics on screen at once | warning |
| Text smaller than 24 px | warning |
| A headline shrunk to fit its width; a layer whose entrance is outside its scene | warning |

## Design rules for viral explainers (what the checks cannot see)
1. One idea per screen: a drawing of the thing, a number, or a headline of 2–6 words. The caption carries the sentence.
2. Two colours of emphasis at most: white + accent, plus red only for a warning.
3. Every element enters on the word that names it (`at: "…"`); nothing appears "a bit before".
4. Motion with intent: counters for money, scramble for unknown figures, slam for a verdict, brackets to point,
   dimming for the losing option, a document that shrinks away when the next step starts.
5. Simulated documents say so ("SIMULACIÓN · DATOS FICTICIOS") and redact personal data.
6. Generated video only where reality helps; the text over it sits on a scrim.
