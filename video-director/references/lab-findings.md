# Lab findings — measured, not assumed

Measured on Higgsfield, 7 Dec 2026: 59 paid calls, 661.95 credits, and the ledger matched the provider balance
to the cent. Every clip went through the producer's QC scripts: `clip_qc` for format, cuts and pops, `speech_check`
for words and voice, and `face_tools` for identity and lip sync. A person also reviewed contact sheets.

**Use these as priors, not laws.** Models change every week. Re-quote prices at the start of every project with
`catalog.py`, and re-test any claim the plan depends on with one cheap clip.

## Prices (credits, quoted 7 Dec 2026, 9:16)
| Model | Settings | Per second | Notes |
|---|---|---|---|
| seedance_2_0_mini | 720p, with or without audio | **1.0** | Cheapest clip model that talks |
| kling_o3_flf | std, start and end frame | **1.0** | Cheapest start→end transformation |
| wan3_0 | 720p, with or without audio | 1.5 | 30 fps output |
| kling3_0 | std / pro silent / pro with sound | 1.5 / 1.75 / 2.5 | Pro renders 1076x1928 |
| minimax_h3 | 2K (1440x2560) | 2.0 | **Best resolution per credit** |
| gemini_omni_flash_1_2 | 720p | 2.25 | Refused a beach prompt as nsfw (refunded) |
| magi_2 | 1080p with audio | 2.5 | |
| seedance_2_5_flash | 720p | 5.0 | |
| seedance_2_5 | draft 480p / 720p / 1080p | 3 / 7 / 16 | Audio does not change the price: always ask for it |
| seedance_2_5 | **finalize a draft** | **16** | Always billed as 1080p, whatever resolution you pass |
| veo3_1 | fast | 4.0 | Audio always on |
| sync_so | lip sync on a clip | 3.6 | Needs `input_video` + `input_audio` |
| intone | talking head from a voice | ~70 for 6.6 s of voice | Output = voice length + about 2.5 s |
| soul_2 / seedream_5_5 / nano_banana_2 / gpt_image_2_6 | 2K image | 0.12 / 1.5 / 2 / 1.75 | Per image |

Audio through the provider, quoted 8 Dec 2026: `text2speech_v2` (ElevenLabs voices) **2.1** for a whole script of
~620 characters, **0.15** for one line (each call has a minimum: one call for the script beats one per line);
`elevenlabs_music_v2_5` instrumental **~0.145 / s** (40 s = 5.82).

Jobs can report another model ID than the one requested (`nano_banana_2` → `nano_banana_flash`,
`soul_2` → `text2image_soul_v2`). The bill follows the quote. A 50 % "cashback" announced on Seedance 2.5 jobs had
not reached the balance by the end of the session: never budget with it.

## L1 — Realistic host in a location (vlog, one Spanish sentence of 21 words, about 6.5 s)
**Casting: the face first, then the person in the location** (identity = cosine vs the face image; same person ≥ 0.50)
| Route | Identity |
|---|---|
| Seedream 5.5 + face as reference | 0.64 – 0.67 |
| Nano Banana 2 + face as reference | 0.57 – 0.59 |
| Soul 2 + face as `image` reference | 0.19 – 0.23 (**ignores the face**: Soul needs Soul ID training for identity) |
| Soul 2, text only, same description | 0.31 (another person) |

**Talking clips with native audio** (start = the host already in the location):
| Model | Words heard (WER) | Identity (median) | Voice vs. the approved TTS |
|---|---|---|---|
| seedance_2_5 | exact | 0.58 | 0.42 (another voice) |
| seedance_2_0_mini | one word repeated ("agua, agua") | 0.57 | 0.36 |
| wan3_0 | exact | 0.59 | 0.42 |
| veo3_1 | exact | 0.61 | 0.46 |
| kling3_0 pro | **MISMATCH** ("paya", "vacilla"); lip-sync metric BAD | 0.54 | 0.48 |

Every native-audio clip invents **its own voice**. Two clips of the same written voice description score 0.60–0.68
against each other, so they sound like relatives, not like the same person. For more than one talking clip, or when the
voice must be a chosen one, use one of these:
| Route | Voice match with the approved track | Cost for about 7 s | Notes |
|---|---|---|---|
| `audio_references` on **wan3_0** | **0.95 – 0.96** | 10.5 | Lips follow our track; words exact |
| `audio_references` on **seedance_2_0_mini** | 0.92 | 7 | Said "Mira" for "Miren" (check the words) |
| `audio_references` on seedance_2_5 | 0.70 (re-voiced, close) | 49 | Not worth 7x the price for this |
| `sync_so` on a silent clip | 0.999 (our track, untouched) | 12 + 25 | Identity drops to 0.53 (re-rendered mouth) |
| `intone` (character + location + voice) | 0.77 | 70 | Best natural staging. It **adds a 2.4 s pause** inside the take: re-cut it |

**Decision:** for one cheap talking clip, use Wan 3.0 or Seedance mini with native audio and check the words. For a host
who speaks in several clips, use **ElevenLabs → Wan 3.0 with `audio_references`**, a clip per complete phrase. Kling
must not speak Spanish. Avoid swimwear words in beach prompts: Gemini refused one, and the other models drift toward
"bikini".

## L1b — "Born in the location" casting (the Ethan template)
- Text only, the same description on 3 models, in a clinic: Soul 2 gives the most phone-photo realism but ignored
  "off-camera" and the framing. Nano Banana 2 followed framing, gaze and props best. Seedream gave the most literal
  wardrobe (a button shirt) and the most "stock" polish.
- Two text-only renders of the SAME description score **0.46**: a look-alike, not the same person. Text alone never
  holds a character: one image must become the reference.
- **The clinic frame as the reference for a new location (the street at dusk):** NB2 **0.85**, Seedream **0.75**. That
  beats the neutral studio face as the reference (0.57–0.67). Lighting and skin already match a real place, so the
  model changes less.
- **Decision:** cast the character *inside the first story location*, pick the best take, and use that frame as the
  identity reference for every other location. A studio face is still useful when the person never appears in a
  "first" location (ads with many backgrounds) or to train Soul ID.

## L2 — Realism, action (a fisherman in a storm, i2v from one 2K still, 5 s)
- All 5 models kept the person and the boat. Kling pro and Seedance 2.5 were the most dramatic, with a wave
  covering the frame; their colour drift was 0.62–0.64, so the end looks different from the start.
- MiniMax H3 delivered 1440x2560 at 2/s, with steady identity and the lowest drift: the best realism per credit.
  Seedance mini and Wan were solid and cheaper, but softer.
- **Decision:** for realistic b-roll, use MiniMax H3 by default. Use Seedance 2.5 only when one hero shot needs its
  physics. Wan and Seedance mini are the budget options.

## L3 — Drawn and handmade styles (the same scene in anime, clay and paper cut; NB2 still → i2v 5 s)
- The style **holds when the start image is in the style**. All 9 clips (Kling std, Seedance mini, Wan) kept anime,
  clay or paper; style drift stayed ≤ 0.29 colour and ≤ 0.11 edges, with no slide toward photo-real.
- None moved "on twos" by itself. Clay and paper cut move little (mean motion 1.3–3.4), and `held_frames` there means
  slow, not stepped. **Stepped motion is added in post** (`assemble.py --on-twos`).
- Text-only style frames were all usable at 2 credits each, for anime, clay, paper cut, 3D feature, watercolour and
  documentary photo.

## L4 — Transformation A → B with start + end frames (5 s)
- All 6 models morphed gradually and reached the end frame: Kling 3.0 std, Kling O3 FLF, Seedance mini, Wan, MiniMax H3
  and Seedance 2.5. The largest one-frame step was 13 % (Kling std), and the others were ≤ 7 %.
- An earlier "Kling start+end jumps" result came from a non-centred subject with a big scale change. Centred
  subjects of similar size morph well. `clip_qc --transition` measures it, so test first and don't assume.
- **Decision:** use kling_o3_flf (1/s) for centred morphs. Pay more only when the end frame needs a camera move.

## L5 — Several shots inside ONE clip ("Hard cut to.") and draft mode
Three shots in 10 s (selfie line 1 → wide walk → selfie line 2), with the face and the beach as references:
| Model | Cuts (plan: 3 s, 6 s) | Words | Continuity |
|---|---|---|---|
| seedance_2_5 draft (480p) | 2.67 / 6.33 | exact | Same light and wardrobe |
| wan3_0 | **2.93 / 6.57** | exact | Same light; walks *toward* the tower as asked |
| seedance_2_0_mini | 2.42 / 7.50 | exact | **Light changed** (sun in frame) and the shirt changed between shots |

- Multi-shot clips work, and each model held the person (identity 0.61–0.62) and the exact words. The voice is still
  invented per clip, though: compare it with `--voice-ref`.
- Cuts between similar shots are invisible to ffmpeg's scene score. `clip_qc` now classifies spikes as cuts or pops.
- **Draft → final keeps the take.** Frame correlation was 0.997, the voice scored 0.85–0.88 against the draft, the word
  timings were the same and the output was 1080x1920. The finalize call **must repeat the prompt and the references**
  together with `draft_job_id`, or the request is rejected.
- **Economics:** draft 3/s + final 16/s. Compared with blind 1080p takes at 16/s, a draft pays off once more than
  about 19 % of takes would be rejected, which is normal for talking or acting shots. Previewing 3 drafts and
  finalizing the best costs 25/s, against 48/s for three blind 1080p takes. **For a 720p delivery it never pays**:
  no 720p finalize exists, and a fresh 720p take costs 7/s.

## L6 — Hybrid reels: web layer + a few generated shots (two Spanish explainers, 40–46 s)
| Item | Consumer-advice reel | Tech explainer with one recurring character |
|---|---|---|
| Shots | 3 web + 1 i2v + 1 still moved in code | 4 web + 3 i2v of one invented developer |
| Credits | **15** (2 frames + one 6 s minimax_h3 clip) | **44** (2 casting takes + 2 frames + 3 × 6 s minimax_h3) |
| All generated instead (estimate) | ~95–130 with retries | ~110 before retries (46 s at 2/s + frames) |
| Web render | 1224 frames in 2 min 12 s on 3 Chromium workers | 1372 frames in ~100 s |
| Identity | — | frames 0.75 / 0.61, clip medians 0.85 / 0.69 / 0.59 (all ok) |
| Delivery | −14.0 LUFS, −1.5 dBTP, QC clean, the ledger matched the balance | same |

- **Information beats cost nothing as web layers** (numbers, documents, stamps, forms, chat bubbles, chips, a
  counter). Pay for a generated shot only where a real image carries the line: a person's frustration, a dashboard at
  night.
- **Text the voice names lands on the word**: layers anchor to the voice's word times. Search a phrase anchor **from its
  scene start**, because a word said twice matched 25 s early.
- **Names the TTS mispronounces:** write `tts_text` with the same word count ("Claude" → "Clod", "USB" → "u-ese-be"). The
  voice says them right and the captions keep the real spelling. Whisper's "Klot", "quilometraje" or "tiene 6" for
  "tienes 6" are benign in `speech_check`.
- **minimax_h3:** 4 s 2K failed twice on one frame (refunded); 6 s then worked 4/4. Ask for 6 s, and keep a
  `still_motion` fallback (the frame with a slow push in code) so a failed clip never blocks delivery.
- "Very slow push-in" still gave a strong push: ask for a static camera for a held close-up. Put the action in the
  first 4–5 s; one clip went back to typing after 4.5 s.
- `nano_banana_2` jobs ran as `nano_banana_flash` at the quoted price: record the served model.

## L7 — A third hybrid reel, audio through the provider (8 Dec 2026)
- **Narration in one call** (`text2speech_v2`, ElevenLabs voice) then split per piece with local Whisper
  (`voice.py split`): one intonation, word times within a frame, cheaper than one call per line. `list_voices` has
  no language field: test 2–3 voices with one line each. Hyphenated `tts_text` ("u-ese-be") is read as one
  word, and `script_check` predicted the length correctly.
- **Music from the same provider** (`elevenlabs_music_v2_5`): no second account, one budget.
- **No SFX worth generating** for an explainer's graphics: the synthesized kit (`sfx_kit.py`) covers whoosh, pop,
  impact, ticks and click at 0 credits.
- **minimax_h3**: 5–7 min per clip; "6 s" delivered 6.58 s at 24 fps with 32 kHz audio.
- **Identity**: a clip animated from the casting frame scored 0.90; a new frame scored 0.66 and its clip 0.51
  (glasses reflections and a zoom). Animate from frames ≥ 0.70 or from the casting frame.
- **Macros of chips** got fake letters, and "heat shimmer" became smoke after 3 s (see `prompting.md`).
- `nano_banana_2` was again served as `nano_banana_flash` at the quoted price.
- Two engine bugs found and fixed: whip and slide transitions moved the picture twice as far (0.6–0.9 s of empty
  screen; the QC now measures coverage), and a graphic anchored to the last word before a cut was on screen for
  0.3 s (anchor to the first mention).

## QC calibration (what the numbers mean)
| Check | Pass | Look closer | Fail | Reliability |
|---|---|---|---|---|
| `face_tools identity` (median) | ≥ 0.50 | 0.42 – 0.50 look-alike | < 0.42 | High |
| `speech_check` WER (digits = words) | ≤ 0.10 | — | > 0.10 | High; a pause inside a sentence fails |
| `speech_check --voice-ref` | ≥ 0.80 same voice | 0.68 – 0.80 listen | < 0.68 another voice | High for "same or not"; needs ≥ 2 s of speech |
| `clip_qc` cuts and pops | — | Any cut the plan did not ask for; any pop inside the used range | Black frames, wrong aspect, too short | Validated on L4 and L5 |
| `face_tools lipsync` | ≥ 0.06 | 0.03 – 0.06 | < 0.03 | **Advisory only**: it caught Kling's failure but also scored a silent clip "ok" against audio it never heard. A person must watch the lips |

Pauses: models leave 2–5 s silences between lines. That is right when a non-talking shot sits there (L5) and wrong
when one shot holds two lines (intone, 2.4 s). The producer re-times the edit from the measured word times and never
stretches a phrase.
