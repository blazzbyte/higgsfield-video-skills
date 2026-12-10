# plan.json: the contract between the director and the producer

One JSON file. The director writes it and `plan_check.py` validates it. The producer executes it and never changes
the creative content without the user's approval. Times are in seconds unless a key ends in `_f` (frames).

```json
{
  "version": 1,
  "title": "Ethan's night",
  "brief": {
    "goal": "60-second true-style story for Reels", "audience": "general, Spanish speakers",
    "aspect": "9:16", "width": 1080, "height": 1920, "fps": 30, "duration_s": 45, "duration_mode": "max",
    "language": "es", "budget_credits": 300
  },
  "factual": {
    "is_factual": false, "real_people": false,
    "sources": [{"claim": "M7.1, 4 Dec 2026", "url": "https://…", "checked": "2026-12-07"}],
    "recreation_label": "Recreación con IA"
  },
  "style": {"look": "doc_realism", "picture_words": "…", "motion_line": "…",
            "motion": {"spec": "motion.json", "accent": "#FFD21F"}},   // only when shots use the web layer
  "voice": {
    "mode": "tts",                      // tts | native | none
    "provider": "higgsfield",           // billed in credits like every other job
    "model": "text2speech_v2", "variant": "elevenlabs", "voice_type": "preset",
    "voice_id": "(choose)", "voice_name": "…", "candidates": 3,   // "(choose)": test 3 voices with one line first
    "pieces": [
      {"id": "A", "text": "Ethan llevaba tres noches sin dormir.", "target_s": 0.5},
      {"id": "B", "text": "Esa mañana, por fin, alguien lo escuchó.", "target_s": 4.0}
    ]
  },
  "characters": [
    {"id": "ethan", "role": "protagonist", "states": ["tired", "relieved"],
     "spec": "cast.json#ethan", "ref": null, "voice": "tts"}
  ],
  "locations": [{"id": "clinic", "description": "small public clinic, pale green walls…", "ref": null}],
  "shots": [
    {"id": "SH01", "piece": "A", "starts_at": {"piece": "A", "word": "Ethan"},
     "demonstrates": "He is exhausted: we see the dark circles and the waiting.",
     "technique": "i2v",
     "characters": [{"id": "ethan", "state": "tired", "action": "sits on the examination table, rubs his eyes"}],
     "location": "clinic",
     "prompt": {"frame": "…", "motion": "…"},
     "model": {"frame": "nano_banana_2", "clip": "minimax_h3"},
     "settings": {"clip": "2K"},
     "seconds": 4, "audio": "none",
     "overlay": [{"type": "caption"}],
     "label": null}
  ],
  "graphics": [{"id": "logo", "type": "image", "path": "assets/logo.png", "from_s": 40.0, "to_s": 45.0,
                "box": [0.25, 0.42, 0.75, 0.52]}],
  "captions": {"mode": "karaoke", "keywords": ["escuchó"], "max_chars": 26},
  "music": {"mode": "generate", "provider": "higgsfield", "model": "elevenlabs_music_v2_5",
            "prompt": "sparse piano, hopeful, no vocals", "seconds": 46, "duck_db": -9, "level_db": -8},
  "sfx": [{"from": "motion_cues", "kit": "sfx_kit"},       // the graphics' cues, played with the synthesized kit
          {"shot": "SH01", "offset_s": 0.3, "prompt": "distant ambulance siren", "gain_db": -18}],
  "jobs": []
}
```

## Fields the checker enforces
| Field | Rule |
|---|---|
| `voice.pieces[].text` | A complete sentence (ends in . ! ? …). Each is recorded and played whole: never split by a cut |
| `voice.pieces[].tts_text` | Optional spelling the voice says right, same word count ("u-ese-be" for "USB", "treinta-y-cinco" for "35"); captions keep `text` |
| `voice.provider` | `higgsfield` (default): one `text2speech_v2` call for the whole script, split into pieces by `voice.py split`. While `voice_id` is `"(choose)"`, `candidates` one-line tests are budgeted |
| `music.model` | `elevenlabs_music_v2_5` (instrumental, priced per second) unless the user brings a track |
| `shots[].demonstrates` | Required. One sentence: what the viewer must understand, tied to the line playing |
| `shots[].piece` | The piece it plays under, or `null` with `"no_voice": true` |
| `shots[].starts_at` | Where the cut falls. Either `{"piece", "word"[, "nth"]}` (cut in the gap before that word), `{"piece", "at": "start"\|"end", "offset_f"}`, or `{"after_shot", "frames"}` |
| `shots[].technique` | One of: `t2v`, `i2v`, `start_end`, `multi_shot`, `talking_native`, `talking_audio_ref`, `talking_lipsync`, `talking_head`, `still_motion` (a still moved in code), `motion` (web layer, 0 credits), `code_graphic`, `stock` |
| `shots[].pieces` | Optional list of every piece a long shot plays under (web shots often hold several lines). `piece` is the first |
| `shots[].motion_scenes` | Required for `motion`: the scene ids in `motion.json` that draw the shot. A scene may also sit over a generated shot |
| `shots[].fallback` | Optional technique if the generated clip fails twice (usually `still_motion` from the shot's frame) |
| `shots[].characters[].state` | Must be one of the character's `states` |
| `shots[].model.*` | Must exist in `catalog.json`, support the roles the technique needs, and the seconds must fit its duration range |
| `characters[].role` | Required when the character is in ≥ 2 shots |
| `factual.sources` | Required when `is_factual` is true. Recreated shots need `label`, or one `factual.global_label` shown over the whole video ("Recreación") |
| `style.motion.spec` | When set (or with `plan_check.py --motion file`), the scenes are checked: each exists and belongs to a shot, phrase anchors are spoken in the script, layer types are known, headlines are short, backgrounds are not flat black |
| Prompts | No requests for readable text, logos, signs or brand names. No real people unless documented consent is given |

A web shot in the list looks like this (no job, no credits):
```json
{"id": "SH01", "piece": "P01", "pieces": ["P01", "P02", "P03"], "technique": "motion", "motion_scenes": ["S1", "S2"],
 "demonstrates": "A progress bar crawls while a stopwatch keeps running", "seconds": 18.2, "audio": "none"}
```

## `jobs` (derived by `plan_check.py --write-jobs`; edit only to add extras)
```json
{"id": "SH01-frame", "phase": "frames", "model": "nano_banana_2", "settings": "2k image", "count": 1},
{"id": "SH01-clip",  "phase": "clips",  "model": "minimax_h3",   "settings": "2K", "seconds": 4, "count": 1}
```
Audio through the provider becomes jobs too:
```json
{"id": "VOICE-try", "phase": "audio", "model": "text2speech_v2", "settings": "elevenlabs,one line", "count": 3},
{"id": "VOICE",     "phase": "audio", "model": "text2speech_v2", "settings": "elevenlabs,whole script", "count": 1},
{"id": "MUSIC",     "phase": "audio", "model": "elevenlabs_music_v2_5", "settings": "instrumental", "seconds": 46, "count": 1}
```
The phases are `refs` (cast and locations), `frames` (start or end frames), `clips`, `fix` (lipsync, upscale,
finalize), `audio` (narration, voice tests, music) and `extras`. `estimate.py` prices them, and `--write-budget`
turns them into the producer's caps, with `planned` (the cost without retries) per phase.
