# Casting: people who stay the same person

## The measured route: born in the location (Lab L6)
1. **Casting frame:** the character described in words, **already inside the first story location**, in the
   framing that story needs. Make 2–3 takes on nano_banana_2 (2 credits each) and pick the one that is most "this
   person".
2. **That frame is the identity reference** for every other location and frame. Use the `image_references` role
   and **no facial description in words** in later prompts: describe only what changes (place, light, action,
   wardrobe).
3. **Measure:** `face_tools.py identity casting.png frame*.png`. Same person ≥ 0.50; a look-alike falls between
   0.42 and 0.50 (a person decides); below that, regenerate.

| Reference route (Lab) | Identity in a new location |
|---|---|
| Casting frame born in the location → nano_banana_2 | **0.85** |
| Casting frame born in the location → seedream_5_5 | 0.75 |
| Neutral studio face → seedream_5_5 / nano_banana_2 | 0.64 – 0.67 / 0.57 – 0.59 |
| The same written description on two models (no reference) | 0.46: a look-alike |
| soul_2 with an image reference | 0.19 – 0.23: ignores it (use Soul ID training instead) |

A neutral studio face is still the right start in three cases: the person has no "first location" (ads with many
backgrounds), you plan to train Soul ID, or a wardrobe-continuity sheet is needed for a long story.

## The casting prompt (the "Ethan" template)
Order: **framing → who → age → demeanour → anchor traits → wardrobe → pose/action → place → light → gaze → lens →
realism → exclusions.**

> Medium close-up of the patient, Ethan, a man in his early thirties, ordinary and tired: short messy dark brown
> hair, light stubble, faint dark circles, a plain white crew-neck t-shirt. He sits on the edge of an examination
> table in a small public clinic, pale green walls, a paper sheet on the table, a blood-pressure cuff on the wall
> behind him, cool fluorescent light from above mixed with grey daylight from a window on the left. He looks
> slightly off-camera, waiting. 35mm lens at eye level, natural skin texture with pores and slight redness, no
> makeup, documentary photograph. No text, no signs, no posters.

Why each part is there:
- **Name + role** ("the patient, Ethan") gives the model a social register, and the plan a handle.
- **Age as a band** ("early thirties"). Origin is given in words of place ("from Veracruz"), never as "ethnicity".
- **2–4 anchor traits** that survive every shot (hair cut and colour, facial hair, one mark). One of them is the
  *strong anchor* that tells the character apart at a glance.
- **Wardrobe, positive and specific.** "Plain white shirt" became a t-shirt on one model and a button shirt on
  another (Lab L6). Write "white crew-neck t-shirt" or "white button-up shirt, sleeves rolled".
- **Light with a direction and a source.** "Kitchen" alone gives an empty wall; name the furniture, the materials
  and the palette.
- **Gaze and expression mid-action** ("waiting", "mid-sentence"), never "smiling at camera", unless it is a vlog
  selfie.
- **Realism tail** for live action: lens, eye level, skin texture, no makeup, documentary photograph. Never use this
  tail in drawn looks.
- **Exclusions:** no text, signs or posters (models put fake lettering on any visible surface).

## Carry-over prompt (new location, same person)
> The same man as in the reference image (same face, hair, stubble and tired eyes; same white crew-neck t-shirt),
> now with a dark grey zip jacket over it. He stands under a bus-stop shelter on a city street at dusk, light
> drizzle, sodium street lights and blurred headlights behind him, holding a small plain white paper bag, looking
> down the street. Medium shot, 35mm at eye level, documentary photograph, natural skin texture. No readable text,
> no signs, no logos.

Name the parts that must stay ("same face, hair…"); never re-describe the facial features themselves.

## Several characters: the line-up
- Every pair that shares a scene must differ in **≥ 2 of 4 anchors**: age band, hair (colour, length or texture),
  facial hair or glasses, and build. `cast_prompt.py` checks this.
- The wardrobe tone follows the role: protagonist and antagonist never share a colour family.
- A second outfit: a new casting frame in the new outfit, with the first casting frame as the reference. Measure
  the identity again.

## States and roles
Each recurring character has a `role` (what it does in the story) and the `states` it may show. A shot may use
only those states. If a line says "watches over you 24/7", no shot may show that character asleep. `plan_check.py`
flags contradictions it can detect, but read every shot's `demonstrates` against its line yourself.

## Drawn and 3D characters
There is no face photo and no flat-lay. Make the character sheet **from text in the look's picture words**
(`styles.md`): front, three-quarter and back on a neutral ground. Use that sheet as the reference for every frame.
No photographic words.

## Safety
No real people or public figures, no "looks like [celebrity]", and no minors in risky or intimate scenes. For
real events, the people are composites, never the real victims' faces.
