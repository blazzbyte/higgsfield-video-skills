# QC: what each check means and what to do

Automatic checks decide what a person must look at. They do not replace the person. The thresholds come from
the Higgsfield lab of 7 Dec 2026 (59 generations), and the planning skill's `lab-findings.md` has the details.

| Check | Command | Pass | Look closer | Fail → action |
|---|---|---|---|---|
| Same face | `face_tools.py identity REF FILES` | median ≥ 0.50 | 0.42–0.50 `LOOKALIKE`: a person decides | < 0.42 `DRIFT` → regenerate the frame from the casting frame |
| Same face, clip vs its frame | same, on the clip | A clip scores lower than its frame: 0.66 frame → 0.51 clip with glasses reflections and a zoom; 0.90 from the casting frame itself | Start frames < 0.70 | Animate from frames ≥ 0.70, or from the casting frame |
| Exact words | `speech_check.py MEDIA --text "…"` | WER ≤ 0.10 (digits = words) | — | `MISMATCH` → audio-reference route or another model |
| Phrase integrity | same (pauses) | No pause ≥ 0.9 s inside a sentence | Long pauses *between* sentences: re-cut from the word times | `phrase_break` → re-take |
| Same voice | `speech_check.py MEDIA --voice-ref APPROVED` | ≥ 0.80 `same` | 0.68–0.80 `CLOSE`: listen | < 0.68 `OTHER` → audio-reference route |
| Format and length | `clip_qc.py CLIP --need-seconds S` | Aspect ±1 %, duration ≥ need | — | Wrong aspect or too short → regenerate (or move `in`) |
| Cuts and pops | `clip_qc.py` | Cuts only where the prompt asked | Pops outside the used range are fine | A pop inside the range → move `in`, cover with a cut, or regenerate |
| Frozen start | `clip_qc.py` | The first second moves | — | Trim the start (`in` ≥ 1 s) |
| Held frames | `clip_qc.py --style live\|animated` | live ≤ 35 % (stutter), animated ≥ 15 % (on twos) | A frame counts as held only when it barely changes between moving ones, so a slow push from a static camera no longer trips it | Stutter in the used range → move `in` or regenerate |
| Style drift | `clip_qc.py --style animated\|live` | colour ≤ 0.45, edges ≤ 0.45 | Above: compare the first and last frame | Use the part that holds the look |
| Morph progress | `clip_qc.py --transition START END` | max step ≤ 25 % per frame | — | Cover the jump with a flash or a cut |
| Lip sync | `face_tools.py lipsync VIDEO [--audio]` | ≥ 0.06 | 0.03–0.06 | < 0.03 → **always watch it**: the metric scored a clip that never heard the audio as "ok" |
| Captions | `captions.py … --faces` | Inside the safe zone, off faces | — | Exit 1: move or split the group |
| Final | `final_qc.py` | Exact frames, −14 ±1 LUFS, TP ≤ −1 | Black or frozen stretches | Fix and re-run the final steps |

## What the person reviews (the contact sheets make this quick)
- Frames: is it the same person, is there lettering on any surface, are the hands and anatomy right, does it
  **show** what `demonstrates` says?
- Clips: the action happens in the used range, there are no extra limbs or morphing objects, the lips match the
  words (for talking clips), and the look holds.
- Final: the captions are readable and timed, the logo and claims are exact, the mix is clear (voice over music),
  and the ending lands.

## Order of fixes (cheapest first)
1. Use a different part of the same clip (`in`).
2. Re-cut: a shorter shot or a cut to cover it.
3. Cover with a code graphic or a still with a slow zoom.
4. Regenerate with the same approach (attempt 2).
5. Change the approach (model, technique, prompt), and tell the user why.
