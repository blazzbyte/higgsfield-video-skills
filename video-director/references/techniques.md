# Technique finder

First find the request, then read its recipe, then price it with today's quotes. "Lab" marks a step measured in
`lab-findings.md`. Costs are for a 30 s, 9:16 video at the prices of 7 Dec 2026, retries included, and are only
an order of magnitude: always re-estimate.

| The user asks for… | Technique (mix freely) | Typical cost / 30 s |
|---|---|---|
| Advice, data or a warning told with on-screen text (a buying tip, "3 errors when…", a price comparison) | **Web motion reel** (all-web) or **hybrid**: animated titles, numbers, documents and captions in code + 0–3 generated shots | 0 – 30 |
| A factual explainer (an earthquake, an election, a scientific fact) | **Hybrid documentary**: code maps and charts + real licensed footage + AI recreations only for what has no footage, labelled | 40 – 150 |
| "How X survived Y" (a true-style story) | **Cast chain** + i2v per beat + TTS narration; a cut every 2–4 s | 120 – 350 |
| "What would happen if…" | Concept still per beat + i2v. A stylised or "speculative documentary" look is fine and cheaper | 60 – 200 |
| A vlog or host in a real place (Cancún beach) | **Host born in the location** + talking clips (audio ref) + b-roll i2v | 100 – 300 |
| A product ad | Product photo as a reference in the frames + short i2v + **the product, logo and price in code**. Classic UGC review → the provider's UGC workflow | 80 – 250 |
| A mascot or brand character ad | Character sheet / Element + frames + i2v + a brand graphics layer | 150 – 250 |
| A technical explainer (how X works) | **Code diagrams** for the mechanism + AI visual metaphors without text + a text layer in code | 30 – 120 |
| An animated story (anime, clay, paper, 3D) | A style still per shot (from text) + i2v; "on twos" in post; no photographic words | 50 – 150 |
| A transformation (A becomes B) | Start+end frames on kling_o3_flf (Lab: smooth morph). If it jumps, cover it with a flash cut | 5 per morph |
| Fast montage of a place or an activity | One multi-shot clip ("Hard cut to.") per location (Lab), or 1–2 s i2v cuts | 30 – 90 |

## Recipes

### Web motion reel / hybrid (text and data on the voice)
The format of the classic social explainer: a punchy headline per line, numbers that count, a document that zooms
in, a stamp that slams, captions with the key word in yellow. Everything is drawn in code by the producer's motion
layer (`references/motion.md`), on the voice's word times, so it costs 0 credits and every letter is right.
1. Script in complete pieces, one idea each; the key word of each line is the word that appears on screen.
2. Per line, decide: **information** (price, name, document, comparison, question, CTA) → a web scene;
   **feeling of reality** (a face reacting, hands at work, a place) → a generated shot (i2v from a
   frame, 6 s). Keep 0–3 generated shots in 40 s; each one gets a `still_motion` fallback.
3. Web scenes: a background with depth (spot, gradient, night city, a dimmed photo), never flat black; one moving
   focus at a time; headlines ≤ 6 words; the scene changes with the idea (whip, zoom or slide). The kit: text, number
   (count/scramble), card (a form or certificate), stamp, pill, badge, icons, brackets, bars, form,
   comment bubble, images (logo, product photo).
4. Generated shots under the web layer: leave the scene's background `none` and keep text off faces.
5. Sound: the web layer emits cues (whoosh on a scene change, impact on a stamp, ticks on a count) that play a
   synthesized SFX kit (`sfx_kit.py`, 0 credits).
| Same 40 s reel | Credits | Time to render |
|---|---|---|
| All-web | 0 | ~2 min locally |
| Hybrid (1 i2v clip + 1 still moved in code), measured | 15 | ~2 min + the clip |
| Hybrid with one recurring character (casting + 3 i2v clips), measured on 46 s | 44 | ~2 min + the clips |
| Fully generated (i2v per beat) | ~95–130 | ~15–30 min of generation |

### Hybrid documentary (factual)
1. Research: 3–6 claims, each with a source URL and the date checked, stored in `factual.sources`. If two sources
   disagree, say so in the script ("según el USGS…").
2. Visual inventory: list real footage and photos with licences (agencies, public domain, Wikimedia, NASA, the
   user's own). Real beats AI for credibility.
3. Code graphics: maps (location dot, epicentre rings), numbers that count up, timelines, comparisons. These are
   exact, cheap and never hallucinated.
4. AI only for the impossible shots: inside the building at the moment of the quake, the geology, the "what it
   felt like". Use a documentary photo style, no faces of real victims, and label it "Recreación".
5. Voice: TTS narration, a calm and precise register. Numbers are spoken as words and shown as digits.

### Cast chain (a story with people)
1. A cast spec per character with role, states and anchor traits; `cast_prompt.py` runs the line-up check.
2. A casting frame **inside the first story location**, 2–3 takes on nano_banana_2. Pick one; it becomes the
   identity reference (Lab: 0.85 in a new location).
3. Locations: empty plates with walkable ground in the mid-ground when people enter later.
4. Frames: the character in each location, with the casting frame as the reference and **no facial description
   in words** (words bring in another face). Keep the wardrobe positive and specific.
5. Clips: i2v from each frame, one action per clip and 2–4 s used; minimax_h3 for realism.
6. Narration by TTS, so continuity is easy. If characters speak on camera, see the host recipe.

### Host in a place (vlog, presenter, testimonial)
1. Host born in the location (the casting frame) → 2–4 frames in the shot locations, with the casting frame as
   the reference.
2. Voice: write the lines as complete pieces → TTS through the provider (one take, split by `voice.py split`) →
   `speech_check`.
3. Talking clips: **wan3_0 with the frame as `image_references` and the TTS piece as `audio_references`**, one clip
   per piece (Wan cannot combine `start_image` with reference media). Lab: voice match 0.95, exact words, 1.5/s. Alternatives:
   - seedance_2_0_mini, the same method at 1/s. Check the words.
   - intone, for the most natural staging at about 70 per piece. Re-cut its inserted pauses.
   - A silent clip + sync_so, which keeps our audio untouched. The mouth is re-rendered, so identity drops.
4. B-roll between lines: i2v without dialogue, or a multi-shot clip with its audio muted.
5. One cheap single clip with the model's own voice is fine when only one line is spoken. Still run
   `speech_check`.

### Product ad
- The product image is the source of truth: use it as a reference in every frame and check the shape in review.
  The label, the logo and the price are composited in code, never generated.
- Hook in the first second: an action already happening, not a logo.
- End card: product + benefit + CTA, built by the graphics layer.
- If the user wants classic UGC (a creator reviewing the product), the provider's own UGC workflow (MCP
  `/ugc-video`) is a valid technique. Offer it with its quote.

### Animated looks
- A start frame in the style, from text, using the style's picture words from `styles.md`. Lab: the style holds
  through i2v on Kling, Seedance mini and Wan.
- Describe what **moves** (the main action, then the secondary: hair, cloth, particles). The look is already in the
  frame.
- Add "on twos" in the edit for 2D and stop-motion feels (`assemble.py --on-twos`).
- A recurring character in a drawn style needs a character sheet in that style. Later frames use it as the
  reference.

### Technical explainer
- The mechanism is a code diagram: boxes, arrows, data flowing, counters. AI video gives metaphors only (a
  library that reorganises itself), and never with text in the picture.
- Pace: one idea per 4–6 s, and the diagram builds as the voice names each part.

## Pacing and length
| Language | Comfortable narration | Fast social pace | Too fast |
|---|---|---|---|
| Spanish | 2.4 – 2.8 words/s | 2.9 – 3.2 | > 3.3 |
| English | 2.5 – 2.9 words/s | 3.0 – 3.4 | > 3.5 |
- Hook: the first line is ≤ 2.5 s and the first image is already in motion; no greeting in ads.
- Cut every 1.5–4 s on social; hold longer for emotion or for diagrams.
- Leave 0.2–0.8 s between pieces, more before a reveal.

## Safety and honesty
- No real people or public figures without documented consent; no minors in risky situations; no deceptive
  "real footage" claims.
- Recreations of real events are labelled. Numbers and names come from sources and are rendered in code.
