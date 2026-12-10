# Prompting rules per technique and model

These rules are hypotheses taken from provider guides. Rules marked "Lab" were measured. Models change: when
a rule stops working, test it and update this file.

## Every prompt
- **One action per clip, one camera move per shot.** Two moves make two shots.
- **No readable text**: write "no readable text, no signs, no logos". Surfaces invite lettering (Lab: boats, shop
  fronts, bus stops, posters). Avoid naming objects that carry text ("pharmacy bag" → "plain white paper bag").
- **No macro of labelled electronics** (chips, circuit boards, battery cells, screens up close): the model prints
  fake letters on them every time (Lab, Dec 8). Draw the object in the web layer, or frame it wide and blurred.
- **Effects of air do not hold**: "heat shimmer" turned into smoke after 3 s (Lab, Dec 8). Show heat, cold or
  speed with the web layer (a thermometer, a number) or a person's reaction, not with a visual effect.
- **Positive wording** for wardrobe and set ("buttoned to the collar"), and exclusions only at the end.
- No swimwear words ("bikini", "swimsuit"). Gemini refused a beach prompt as nsfw (Lab), and the others drift.
  Write "light linen shirt over a dark top".
- Speech: put the exact line in quotes and name the language and accent: `says in Spanish with a Mexican accent:
  "…"`. Spell numbers the way they must be said.

## Image → video (i2v)
- The frame already fixes the look. The clip prompt describes **only what moves**: the main action, then the
  secondary motion (hair, cloth, water, particles), then the camera.
- Start the clip with the look's motion line (`styles.md`).
- Size the clip to the use: about 0.4 s of margin on each side, and the model's minimum duration.

## Start + end frames (`start_end`)
- Both frames share the composition, the scale and the camera. Describe a motion that **can** get from one to the
  other ("the brain folds into the chip, particles spiral inward").
- Lab L4: every model morphed centred subjects gradually; kling_o3_flf is the cheapest at 1/s. Large scale or
  position changes may jump, so check with `clip_qc --transition`.

## Multi-shot in one clip (`multi_shot`)
- Number the shots, each with its time range and `Hard cut to.` between them. Give the main action first, one
  camera move, and the line in quotes when someone speaks.
- References: `@image1` (person) and `@image2` (place) with the `image_references` role; omni_reference mode on
  Seedance.
- Lab L5: Wan kept the planned cut times and the light best. Seedance mini drifted (it changed the light and the
  wardrobe between shots). The voice is still invented per clip.

## Talking clips
| Route | How | Lab notes |
|---|---|---|
| `talking_audio_ref` | The frame as `image_references` + the approved TTS piece as `audio_references` (uploaded). Prompt: "…talks to the camera; her voice is exactly the reference audio, word for word, lips synced to it", then what she does while talking and the background sound | wan3_0: voice match 0.95 and exact words. On Wan, `start_image` **cannot** be combined with reference media, so the frame goes in as an image reference and the first frame is not pixel-identical. Check the roles in the catalog for other models |
| `talking_native` | The line in quotes + language and accent | One voice per clip. Kling: wrong Spanish words |
| `talking_lipsync` | A silent i2v clip, then sync_so (`input_video`, `input_audio`) | Keeps our audio; identity drops to about 0.53 |
| `talking_head` | intone: `character_images` + `location_image` + 1–6 voice files | Most natural. Output = voice + about 2.5 s, and inserted pauses must be re-cut |

## Model notes
| Model | Notes |
|---|---|
| seedance_2_5 | Audio is free, so always request it. Draft (480p, 3/s) → `draft_job_id` with the **same prompt and references** → a 1080p final at 16/s, the same take (Lab). Modes: t2v, omni_reference, video_edit, video_extension |
| seedance_2_0_mini | 1/s with audio; good literal Spanish; a `genre` option |
| wan3_0 | 1.5/s, 30 fps, native audio and `audio_references`; `enable_thinking` for complex prompts |
| minimax_h3 | 2K output at 2/s; the best realism per credit (Lab L2) |
| kling3_0 / kling_o3_flf | Good silent motion and morphs; Elements for recurring characters (up to 3 per shot); no Spanish dialogue |
| veo3_1 | Exact Spanish words; audio always on; 4/s |
| nano_banana_2 | 2 credits; follows framing and gaze; the best reference carry-over (Lab L6) |
| seedream_5_5 | 1.5 credits; literal wardrobe; slightly polished "stock" look; good for clean-up passes |
| soul_2 | 0.12 credits; the most phone-like realism from text; ignores image references (use Soul ID) |
| gpt_image_2_6 | Clean graphics, character sheets; exact text only when the text *is* the asset (still prefer code) |

## Provider calls (planning only: listing and quoting are free)
| Need | MCP | CLI |
|---|---|---|
| Models and their parameters | `models_explore(action="list", type="video"\|"image"\|"audio")`, then `action="get"` for one | `higgsfield model list --json`, `model get <id> --json` |
| Price of a request | `estimate_video_cost(params)` / `estimate_image_cost(params)` → `credits`, `quote_ref` | `higgsfield generate cost <model> …` |
| Balance | `balance` | `higgsfield account status` |
A quote's `quote_ref` can be passed to the producer: `params: {"ref": "<quote_ref>"}` generates exactly what was
quoted.
