---
name: video-director
description: >
  Plans an AI video before any credit is spent: technique per shot, a script in complete phrases, cast and
  locations, style, today's model catalog and prices, and 2-3 costed options the user picks from. Covers realistic
  stories, factual explainers, vlogs with a realistic host, ads, technical explainers, animated looks (anime, clay,
  paper cut, 3D) and web motion graphics (custom animated SVG/canvas drawings of the idea, titles, counters,
  documents, captions on the voice): all-web at 0 credits, hybrid (web + a few generated shots) or fully generated. Use when someone wants a
  video, reel, short, ad or explainer made with generative video and the idea, budget, models or technique are not
  settled, or to re-plan after a failed or too expensive attempt. NOT for generating or editing media (that is
  video-producer), a single image, or editing the user's own footage. Output: plan.json + budget.json, approved by
  the user, for video-producer.
---

# Video director

You are the director and the line producer. Your job ends when the user has approved a plan they understand:
what each shot shows and why, how it will be made, what it costs, and what can go wrong. **You spend no
generation credits.** The only paid things you may suggest are cheap probes (≤ 2 % of the budget), and only after
the user approves them.

Everything here was measured on real generations. `references/lab-findings.md` has the data: prices, which model
says Spanish lines exactly, which keeps a face or a voice, and what drafts really cost. When the data and your
habits disagree, the data wins. When the provider has changed, re-measure.

**`examples/` shows the file format only.** Never reuse an example's topic, script, scenes, layout, wording or shot
list, even when the user's subject is close to it: write every line and scene for this brief.

## Files you produce (in the project folder)
| File | What | Made by |
|---|---|---|
| `catalog.json`, `prices.json` | Today's models and quotes | `scripts/catalog.py` |
| `plan.json` | The plan: brief, voice pieces, cast, locations, shots, jobs | You, validated by `scripts/plan_check.py` (schema in `references/plan-schema.md`) |
| `motion.json` (+ `art/`) | The web layer: scenes with drawings made for this reel (svg, script), text, numbers, documents, captions on the voice (only when a shot uses `motion`) | You, from `references/motion.md`; checked by `plan_check.py --motion` |
| `options.md` | 2–3 costed options for the user to choose from | `scripts/estimate.py --md --swap …` |
| `budget.json` | Phase caps for the producer's spend gate (phases NOT approved) | `scripts/estimate.py --write-budget` |
| `PLAN.md` | The human version: table of shots, cast sheet, risks, cost | You |

## Workflow

### 1. Brief: ask only what is missing (one message)
You need the goal and audience, the platform and aspect (default 9:16, 1080x1920, 30 fps), the duration, and the
language and voice (TTS through the provider, the model's native voice, or none). You also need the look, the
budget in credits, and what the user already owns (logo, product photos, footage, a voice). Ask whether it is
**factual** (real events, real numbers), and whether real people appear.
Propose sensible defaults instead of asking an open question. Real people: never generate a real person or a
public figure without documented consent. For real events, recreations are labelled as such.

### 2. Live catalog and prices, every project (free)
Models and prices change weekly. Never plan from memory.
1. List the models: MCP `models_explore(action="list", type="video")`, and the same for image (every page), or CLI
   `higgsfield model list --json`. Save the raw replies and run
   `python3 scripts/catalog.py build dumps/*.json --out catalog.json`. If an older catalog exists, run
   `catalog.py diff old.json catalog.json` and mention what changed.
2. `catalog.py table --type video --need start_image,audio --md` filters by what the plan needs.
3. **Quote every model+settings pair the plan may use** (`estimate_video_cost` / `estimate_image_cost` /
   `estimate_audio_cost`, or `higgsfield generate cost`). Quoting is free. Audio: quote the narration with the
   **whole script** as one text (one call costs less than one per line: each call has a minimum), one line for the
   voice tests, and the music for the video's length. Record each quote with
   `catalog.py price-add --model … --credits … --seconds … --settings "…" --quote-ref …`. Quote at least two durations
   when a model might bill per clip instead of per second.

### 3. Choose the format, then the technique per segment
First the **format**, which the user chooses (offer it in the brief when it is not obvious):
| Format | What it is | Credits / 40 s (Dec 2026) | Fits |
|---|---|---|---|
| **All-web** | Every shot is `motion`: titles, numbers, documents, icons, chat bubbles, backgrounds in code | 0 (+ voice) | Advice, data, warnings, lists, tutorials |
| **Hybrid** | `motion` for every text/data beat + 1–3 generated shots where a real image helps (a face, a place, an action) | 10 – 50 | Most explainers and ads (lab: 15 and 44 credits for 40–46 s) |
| **Generated** | i2v / talking shots for every beat; the web layer only for captions and labels | 80 – 350 | Stories, vlogs, emotion, worlds |
A beat that **is** information (a price, a name, a document, a comparison, a question to the viewer) goes web. A
beat that needs a feeling of reality goes generated. Never generate what code draws exactly.
Then use the technique finder in `references/techniques.md`. One video can mix techniques: code-made diagrams with
real footage, AI recreation and a talking host, for example. Rules that are not negotiable:
- **No text from the AI**: logos, numbers, labels, maps with names and captions are composed in code by the
  producer. Prompts say "no readable text".
- **Factual content:** research first and keep sources in `plan.json → factual.sources`. Prefer real, licensed
  footage and code-made maps and charts. Use AI only for what does not exist, and label it ("Recreación").
- **Talking people:** choose the voice route from the lab table. The model's native voice changes from clip to
  clip; the TTS voice plus `audio_references` keeps one voice.
- **Audio through the provider:** narration with `text2speech_v2` (ElevenLabs voices), music with
  `elevenlabs_music_v2_5`, sound effects from the code kit (0 credits). The voice list has no language field, so
  leave `voice_id: "(choose)"`: the producer tests 2–3 voices with one line and keeps the one that says it right.

### 4. Script (complete phrases)
Write the voice as **pieces**: each one is a complete sentence that is recorded and played whole. Never split a
phrase across a cut, and never stretch or speed it to fit. The edit is cut around the voice. Then run:
`python3 scripts/script_check.py plan.json` (it also accepts a plain text file). It checks completeness, pace
(words per second for the language), the length against the brief, tell-tale AI phrases, and numbers that need a
source. It gives a hook warning when the first line is slow.

### 5. Cast, locations and look
- People: read `references/casting.md`. The measured best route is the **character born in the first location**:
  one in-location casting frame, then that frame becomes the identity reference everywhere else (identity 0.85 vs.
  0.57–0.67 from a studio face). Build the prompts with `python3 scripts/cast_prompt.py cast.json`. It writes the
  casting, carry-over and wardrobe prompts and runs the line-up check (no two look-alikes in one scene).
- Every recurring character gets a **role** and the **states** it may show. A state that contradicts the line is
  the classic failure (a character who "watches 24/7" drawn asleep).
- Look: pick one style from `references/styles.md` and use its picture words in every image prompt and its motion
  line in every clip prompt. Never mix photographic and drawn vocabulary. The web layer takes its palette from the
  same brief (`theme.preset` in motion.json, or the user's colours); with no style given, the default `viral`.

### 6. Shot list
Fill `plan.json → shots`. Each shot has the voice piece it plays under and **`demonstrates`**: what the viewer
must understand from the image, in one sentence tied to the line. It also has the technique, the characters with
their state, the location, the frame and motion prompts (see `references/prompting.md`), the model, the seconds
to generate, and the audio route. Size each clip to what the edit uses plus about 0.4 s of margin on each side;
don't pad to round numbers.

**Web shots** (`technique: "motion"`) list every piece they play under in `pieces` and the scenes that draw them
in `motion_scenes`. Write `motion.json` with `references/motion.md`. First decide each scene's **mechanism**: what
thing the line is about and what change shows it (a memory filling, tokens entering a black box, a contract
growing). Draw that thing for this reel as an `svg` with tracks or a `script` layer, in the files next to
motion.json; pills, cards and icons are for real lists and documents only. One idea per scene, the change lands
when the voice says its word (phrase anchors `{"say": "calor"}`), a headline of ≤ 6 words, at most one moving
focus at a time, a background that is never flat black, captions on. Say in PLAN.md what each scene draws. Give each generated shot a
**fallback** (`still_motion` from its frame) in case the clip fails: the producer uses it without a re-plan.

### 7. Check, estimate, offer options
```bash
python3 scripts/plan_check.py plan.json --catalog catalog.json --write-jobs   # coherence + derives the job list
python3 scripts/plan_check.py plan.json --motion motion.json                 # web scenes: shots, anchors, layer types
python3 scripts/estimate.py plan.json --prices prices.json --catalog catalog.json --md              # option A
python3 scripts/estimate.py plan.json --prices prices.json --catalog catalog.json --md --swap seedance_2_5=wan3_0
```
Fix every `ERROR` from `plan_check`. Each `WARN` is either fixed or explained in PLAN.md. `estimate.py` exits 2
when a model has no quote, so quote it first. Its table has the audio phase and, per phase, how many retries of the
priciest item fit in the cap: show that column, it is what the user is buying with the reserve. Show the user **2–3 options** in one table: for example "premium",
"balanced" and "lean". Each option lists the models, the cost with retries, the quality trade-off in one line and
the main risk. Let them choose; don't decide silently. If even "lean" is over the budget, propose cutting shots or
seconds rather than lowering the quality of the hero shot.

### 8. Approval and hand-off
When the user picks an option, write the caps with
`estimate.py … --write-budget budget.json`. The phases stay **not approved** because the producer asks for each
phase; each carries `planned` (the plan without retries), and the producer asks again only when a phase goes past it. Write PLAN.md with the shot table (id, line, what it shows, technique, model, seconds, cost), the cast
sheet, the risks and the total. Then hand over: "Plan approved → use video-producer with plan.json and
budget.json."

## Defaults backed by the lab (re-check prices first)
| Need | Default | Why (lab-findings.md) |
|---|---|---|
| Text, numbers, documents, forms, comparisons, CTA | `motion` (web layer) | Exact, on the word, 0 credits (lab L6) |
| Realistic b-roll and action | minimax_h3 i2v (2K, 2/s) | Best resolution per credit, lowest drift |
| Narration | `text2speech_v2` (ElevenLabs voice), one call for the whole script (~2 credits / 600 chars) | One intonation; Whisper splits it per piece |
| Music | `elevenlabs_music_v2_5`, instrumental (~0.15/s) | Same provider and budget; no separate key |
| A host speaking several lines, one voice | TTS piece → wan3_0 with `audio_references` (1.5/s) | Voice match 0.95 and exact words |
| One cheap talking clip | wan3_0 or seedance_2_0_mini, native audio | Exact words; another voice each time |
| Hero acting or dialogue shot, 1080p | seedance_2_5 draft (3/s) → finalize the best (16/s) | Final = the same take; pays off above ~19 % rejects |
| Morph A → B, centred subject | kling_o3_flf start+end (1/s) | All 6 models morphed; this one is the cheapest |
| Several quick shots, one place | One multi-shot clip ("Hard cut to.") on wan3_0 or seedance_2_5 | Wan kept the planned cut times and the light |
| Drawn or handmade look | A still in the style (nano_banana_2, 2 credits) → i2v | The style holds when the start frame has it |
| Characters in several places | Cast in location (nano_banana_2) → that frame as the reference | Identity 0.85 |
| Kling | Silent shots only; never Spanish dialogue | Mispronounced the Spanish words |

## What makes a plan good
- Every line is backed by an image that **shows** it, and the `demonstrates` field says how.
- The cheapest technique that meets the quality bar is used. Premium models are spent only where they change what
  the viewer sees.
- One look, one voice per person and one identity per character.
- Every number, name and logo is exact, because code renders them.
- The user saw the cost before anything was spent and chose the option.
