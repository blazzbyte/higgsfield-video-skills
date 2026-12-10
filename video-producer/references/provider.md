# Generating on Higgsfield (MCP tools or CLI)

Both routes reach the same models. The MCP tools work inside chat clients; the CLI (`higgsfield`) works in a
terminal. Pick whichever the session has. Every call that generates is paid: put the ledger gate in front of it.

## The loop for one paid item
1. **Quote** (free): MCP `estimate_video_cost(params)` / `estimate_image_cost(params)` /
   `estimate_audio_cost(params)` → `credits`, `quote_ref`.
   CLI `higgsfield generate cost <model> …`.
2. **Gate**: `ledger.py check --phase clips --item SH03 --model wan3_0 --settings "720p,audio" --est <credits>`.
   For a burst, use `check-batch --file batch.json`, which is all-or-nothing.
3. **Generate** exactly what was quoted: MCP `generate_video_batch(requests=[{"index": 3, "params": {"ref":
   "<quote_ref>"}}])` (≤ 6 per burst, the index = shot number). CLI `higgsfield generate create <model> … --json`.
4. **Wait**: MCP `jobs_wait(jobs=[…], timeout_seconds=15)`, repeated until `all_terminal`. CLI `--wait`.
5. **Fetch + record**: `fetch.py --project . --cost <credits> ID:JOB:URL:clips/SH03.mp4`. It downloads with
   retries, probes the file and records the cost in the ledger. Failed, nsfw or refunded jobs are recorded with
   `ledger.py record --status refunded --cost 0`.

## Media inputs
- **Prior job ids work directly as media values** (a casting frame's job id as `image_references`). No re-upload
  is needed.
- **Local files** (a TTS piece, a logo, a user photo): MCP `media_upload` → HTTP PUT the bytes to the returned URL
  → `media_confirm` with the type (image or audio) → use the media id. CLI flags accept a local path and upload it
  themselves.
- Roles differ by model, so read them in the catalog: `start_image`, `end_image`, `image_references`,
  `audio_references`, `video_references`, `character_images`, `location_image`, `input_video`, `input_audio`.
  The server may re-map a role and says so in `adjustments`.
- Wan 3.0: `start_image` cannot be combined with reference media. For talking with our voice, pass the frame as
  `image_references` and the TTS as `audio_references`.

## Recipes measured in the lab
| Need | Params (on top of model, prompt, aspect_ratio "9:16", duration) |
|---|---|
| Talking with OUR voice (wan3_0) | `generate_audio: true`, medias: frame → `image_references`, TTS piece → `audio_references`; prompt: "…her voice is exactly the reference audio, word for word, lips synced to it" |
| i2v | medias: frame → `start_image` |
| Morph A→B | medias: `start_image` + `end_image`; kling_o3_flf at 1/s |
| Multi-shot, one clip | seedance / wan with `image_references` (person, place), shots numbered with "Hard cut to." |
| Seedance draft | `draft: true` (480p, 3/s). Finalize: the SAME prompt, mode and medias + `draft_job_id`, billed as 1080p (16/s). Leaving out the prompt gives a 422 |
| Lip sync on a silent clip | sync_so: `input_video` (clip job) + `input_audio` (uploaded TTS) |
| Talking head | intone: `character_images` + `location_image` + voice files; the output runs about 2.5 s longer than the voice |

## Audio (narration, music) through the provider
Same credits, same ledger, no second account. MCP `generate_audio` (one call) or `generate_audio_batch`.
| Need | Model and params (checked with `models_explore`, Dec 2026) | Quote 2026-12-08 |
|---|---|---|
| Narration | `text2speech_v2`, `variant: "elevenlabs"`, `voice_type: "preset"` (or `"element"` for a voice made with `create_voice`), `voice_id`, `prompt` = the text from `voice.py text` | whole script (~620 chars): 2.1 · one line: 0.15 |
| Two voices in one take | `elevenlabs_v4` / `elevenlabs_turbo` with a `dialogue` list (speaker + text) | quote first |
| Music | `elevenlabs_music_v2_5` (or v2), `duration` in seconds, `force_instrumental: true`, prompt with "no vocals" (and "no fade-out" for a hard ending) | ~0.145 / s (40 s: 5.82) |
- **One call for the whole script.** Each call has a minimum charge, so 9 calls of one line cost more than one
  call of the script, and one take keeps one intonation. `voice.py split` cuts it per piece.
- **No word timings** come back. `voice.py split` gets them from local Whisper and aligns them to the script.
- **`list_voices` has no language field.** Pick 2–3 voices by name and description, synthesize one line with each
  (0.15 each), run `speech_check.py`, let the user listen. Record the chosen `voice_id` in plan.json.
- Hyphenated spellings in `tts_text` work ("u-ese-be", "treinta-y-cinco"): the voice reads them as one word.
- Generated SFX are for ambiences; the explainer kit (whoosh, pop, impact…) comes from `sfx_kit.py` at 0 credits.

## Gotchas seen in the lab
- The job can report another model id than the one requested (nano_banana_2 → nano_banana_flash). The bill
  follows the quote.
- An "nsfw" refusal can be a false positive (a beach + swimwear words). It is refunded, so record it as refunded
  and re-word the prompt.
- An announced cashback may not reach the balance during the session. Reconcile with what the balance shows.
- `jobs_wait` timeout is ≤ 15 s per call, so poll in a loop. Images take about 10–30 s, clips 1–4 min;
  **minimax_h3 takes 5–7 min per clip**, so launch the batch and do the free work meanwhile.
- minimax_h3 delivers **24 fps, 6.58 s for "6 s", audio at 32 kHz**. `assemble.py` conforms it to the timeline's
  30 fps; use the extra 0.58 s as handle, and never use its native audio as the narration.
- Keep every job id. A failed submission is not a safe retry. Check `jobs_wait` / the generation list before
  re-submitting, to avoid paying twice.
