# Style library (our own wording)

Each look has three parts:
- **Picture words** open every image prompt.
- The **motion line** opens every clip prompt.
- The **post** says what the edit adds.

The golden rule is **one vocabulary**. A drawn look never uses photographic words (photo, lens, 35mm, pores,
grain, bokeh, DSLR). A live-action look never uses drawing words (illustration, cel, line art, render). Mixing them
makes the clip slide between worlds.

Lab L3: anime, clay and paper cut held through i2v on Kling std, Seedance mini and Wan, **when the start frame
was already in the look**. Make the frame first.

## Live action
| id | Picture words | Motion line | Post |
|---|---|---|---|
| `doc_realism` | Documentary photograph, available light, 35mm at eye level, natural skin texture, muted true-to-life colour, ordinary real place | Handheld documentary camera, small natural drift, real-time motion, nothing staged | Light grain optional; no colour grade beyond a slight contrast |
| `phone_vlog` | Spontaneous phone photo, arm's-length selfie framing slightly off-centre, daylight from one side, real skin, unretouched | Phone held by the speaker at arm's length, gentle walking sway, the phone never visible | Keep the native sound; captions bold and centred |
| `cinematic_drama` | Cinematic film still, motivated practical light, shallow depth of field, controlled palette of two complementary hues, composed frame | Slow deliberate camera (dolly or push-in), one move per shot, actions with weight | 2.39 letterbox only if asked; a gentle film grain |
| `bright_commercial` | High-key commercial photograph, clean seamless set, soft wraparound light, saturated brand colours, product razor-sharp | Smooth gimbal move or turntable, crisp snappy actions, no shake | Fast cuts on the beat; brand layer in code |
| `speculative_doc` | Realistic documentary image of a hypothetical scene, plausible materials and weather, neutral observational framing | Observational camera, slow reveal, scale shown by people or vehicles | A "Recreación / hipotético" label |
| `retro_film` | Faded 1990s consumer film photo, warm cast, slight halation, flash-lit or tungsten interiors | Camcorder-like handheld, slight zooms, real-time | 4:3 inside 9:16 or grain + vignette |

## Drawn (2D)
| id | Picture words | Motion line | Post |
|---|---|---|---|
| `anime_cel` | Original Japanese TV-anime frame, clean confident line art, flat cel colours with one shadow tone, painted background with soft gradients | Limited animation: holds between key poses, hair and cloth settle a beat after the body, the camera pans across the painted background | `--on-twos` for character moves |
| `storybook_watercolor` | Hand-painted watercolour storybook illustration, soft wet edges, paper texture visible, gentle limited palette | Slow parallax between painted layers, characters move in simple arcs, the paint texture stays fixed | Optional `--on-twos`; a paper overlay |
| `flat_vector` | Flat vector explainer illustration, geometric shapes, 3–4 flat brand colours, no gradients, thick rounded strokes | Shapes slide, pop and morph with ease-in-out, a clean motion-graphics feel | Usually better as **code** graphics than as AI video |
| `ink_comic` | Inked comic panel, bold black brush lines, halftone dots, dramatic angles, two spot colours | Panels hold, then a single dynamic move; speed lines on action | Hard cuts; a camera shake in post |

## Handmade (stop motion)
| id | Picture words | Motion line | Post |
|---|---|---|---|
| `clay_stopmotion` | Handmade clay stop-motion miniature set, visible fingerprints and tool marks, felt and cardboard props, soft studio light on a small set | Stop-motion animation, puppets move in small discrete steps, a slight boil on the surfaces, the camera locked off | `--on-twos` (Lab: models stay smooth by themselves) |
| `paper_cut` | Layered paper-cut diorama, matte coloured card, cut edges with small shadows between layers, backlit depth | Paper pieces slide and hinge on flat planes, layers parallax, nothing bends like cloth | `--on-twos` |

## 3D
| id | Picture words | Motion line | Post |
|---|---|---|---|
| `feature_3d` | Stylised 3D animated-feature frame, appealing rounded character design, subsurface skin, soft global illumination, rich but controlled colour | Expressive character animation with anticipation and follow-through, a smooth cinematic camera | None |
| `product_cgi` | Photoreal CGI product render, studio HDRI reflections, perfect surfaces, dark or seamless backdrop | Slow orbit or reveal, light sweeps across the surfaces | Logo and claims in code |
| `low_poly` | Low-poly 3D illustration, faceted surfaces, flat shading, pastel sky gradient | Gentle floating camera, objects assemble from facets | None |

## Writing a new look
Write it in the same three parts. Test it with one still (about 2 credits) before planning a whole video in it.
If the user brings a reference image, describe its **medium, line, colour and light** in your own words. Never name
a living artist or a studio, and never copy a franchise's characters or look.
