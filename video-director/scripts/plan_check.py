#!/usr/bin/env python3
"""Validate plan.json before money is spent, and derive the list of paid jobs from the shots.

  plan_check.py plan.json [--catalog catalog.json] [--write-jobs] [--drafts 2] [--casting-takes 2] [--json]

ERRORS (exit 1) — the plan cannot be produced as written:
  schema (ids, pieces, techniques), a shot without `demonstrates`, a voice piece no shot plays under, a state the
  character does not have, a model missing from the catalog or lacking the inputs the technique needs, seconds
  outside the model's range, a factual plan without sources, real people without documented consent.
WARNINGS — a person must fix it or explain it in PLAN.md:
  possible contradiction between what a shot SHOWS and what the line SAYS or the character's role
  (e.g. a character who "watches 24/7" drawn asleep), prompts that invite AI lettering, swimwear words, mixed
  photographic/drawn vocabulary, Kling speaking a non-English line, the same character speaking with native
  audio in several clips (a new voice each time), recreations without a label.
  Silence one warning on purpose with "ack": ["contradiction", "text", ...] on the shot.
--write-jobs fills plan["jobs"] (refs, frames, clips, fix, audio) for estimate.py.
"""
import argparse, math, json, os, re, sys, unicodedata
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

TECH = {  # technique -> (needs a generated frame?, roles the clip model must offer (any of each tuple))
    "t2v": (False, []), "i2v": (True, [("start_image", "image_references")]),
    "start_end": (True, [("start_image",), ("end_image",)]),
    "multi_shot": (False, []), "talking_native": (False, []),
    "talking_audio_ref": (True, [("audio_references",), ("image_references", "start_image")]),
    "talking_lipsync": (True, [("start_image", "image_references")]),
    "talking_head": (True, [("character_images", "image_references")]),
    "still_motion": (True, []), "code_graphic": (False, None), "stock": (False, None),
    "motion": (False, None),  # web motion graphics drawn in code (motion.json): 0 credits
}
CODE_TECH = ("code_graphic", "stock", "motion")
OPPOSITES = [
    ({"asleep", "sleeping", "sleeps", "dozing", "napping", "eyes closed", "dormido", "dormida", "duerme", "durmiendo",
      "ojos cerrados", "siesta"},
     {"watch", "watches", "watching", "awake", "alert", "24/7", "never sleeps", "scanning", "always on", "vigila",
      "vigilando", "despierto", "despierta", "atento", "atenta", "nunca duerme", "escanea", "siempre encendido"}),
    ({"empty", "deserted", "vacío", "vacía", "desierto", "desierta", "sin gente"},
     {"full", "crowded", "packed", "lleno", "llena", "abarrotado", "repleto", "multitud"}),
    ({"parked", "stopped", "stuck", "detenido", "parado", "atascado", "estacionado"},
     {"drives", "driving", "racing", "speeding", "maneja", "acelera", "corre", "en marcha"}),
    ({"broken", "damaged", "ruined", "roto", "dañado", "destruido"},
     {"new", "pristine", "intact", "nuevo", "impecable", "intacto"}),
]
TEXTY = r"\b(sign|signage|logo|label|headline|poster|banner|lettering|typography|letters|brand name|menu|billboard|" \
        r"price tag|caption|newspaper|screen showing|letrero|cartel|rótulo|logotipo|etiqueta|titular|periódico)\b"
NO_TEXT = r"no (readable )?text|without (any )?text|no letters|no signs|sin texto"
NEG = r"\b(no|without|sin|ni)\s+(any\s+|readable\s+|visible\s+)?(text|signs?|signage|logos?|letters|lettering|labels?|" \
      r"posters?|banners?|captions?|letreros?|carteles?|logotipos?|texto)(\s+with\s+letters)?\b"
SWIM = r"\b(bikini|swimsuit|swimwear|lingerie|bathing suit|traje de baño|bañador)\b"
PHOTO = r"\b(photo|photograph|photographic|35mm|lens|dslr|bokeh|pores|film grain|iphone)\b"
DRAWN = r"\b(illustration|cel|line art|cartoon|anime|watercolou?r|vector|drawn|render|clay|paper-cut|stop-motion)\b"
DRAWN_LOOKS = ("anime", "storybook", "flat_vector", "ink", "clay", "paper", "feature_3d", "low_poly", "watercolor")


def has(words, text):
    t = " " + text.lower() + " "
    return sorted(w for w in words if re.search(r"(?<![\w])" + re.escape(w) + r"(?![\w])", t))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("--catalog")
    ap.add_argument("--write-jobs", action="store_true")
    ap.add_argument("--drafts", type=int, default=2, help="drafts per shot when a shot uses draft mode")
    ap.add_argument("--casting-takes", type=int, default=2)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--motion", help="motion.json (default: plan.style.motion.spec)")
    a = ap.parse_args()
    plan = json.load(open(a.plan, encoding="utf-8"))
    cat = json.load(open(a.catalog, encoding="utf-8"))["models"] if a.catalog else None
    E, W = [], []
    brief = plan.get("brief", {})
    lang = brief.get("language", "es")
    look = (plan.get("style") or {}).get("look", "")
    drawn = look.startswith(DRAWN_LOOKS)
    pieces = {p["id"]: p for p in plan.get("voice", {}).get("pieces", [])}
    chars = {c["id"]: c for c in plan.get("characters", [])}
    locs = {l["id"] for l in plan.get("locations", [])}
    shots = plan.get("shots", [])
    fact = plan.get("factual", {})
    if not shots:
        E.append("no shots")
    ids = [s.get("id") for s in shots]
    if len(set(ids)) != len(ids):
        E.append("duplicate shot ids")
    if fact.get("is_factual") and not fact.get("sources"):
        E.append("factual plan without factual.sources")
    if fact.get("real_people") and not fact.get("consent"):
        E.append("real people appear: documented consent is required (factual.consent), and never public figures")
    used_pieces, speakers = set(), {}
    char_shots = {}
    for s in shots:
        sid = s.get("id", "?")
        ack = set(s.get("ack", []))
        tech = s.get("technique")
        if tech not in TECH:
            E.append(f"{sid}: technique «{tech}» unknown ({', '.join(TECH)})")
            continue
        if not (s.get("demonstrates") or "").strip():
            E.append(f"{sid}: missing `demonstrates` (what the viewer must understand from this image, tied to the line)")
        pid = s.get("piece")
        if pid is None and not s.get("no_voice"):
            E.append(f"{sid}: no `piece` (or set \"no_voice\": true)")
        for q in ([pid] if pid is not None else []) + list(s.get("pieces") or []):
            if q not in pieces:
                E.append(f"{sid}: piece «{q}» does not exist")
            used_pieces.add(q)
        st = s.get("starts_at") or {}
        if st.get("piece") and st["piece"] in pieces and st.get("word"):
            if not re.search(r"(?<!\w)" + re.escape(st["word"].lower()) + r"(?!\w)", pieces[st["piece"]]["text"].lower()):
                E.append(f"{sid}: starts_at word «{st['word']}» is not in piece {st['piece']}")
        if s.get("location") and s["location"] not in locs:
            W.append(f"{sid}: location «{s['location']}» not declared in locations")
        said = pieces.get(pid, {}).get("text", "") if pid else ""
        prompt = s.get("prompt") or {}
        shown = " ".join([s.get("demonstrates", ""), prompt.get("frame", ""), prompt.get("motion", "")] +
                         [f"{c.get('state', '')} {c.get('action', '')}" for c in s.get("characters", [])])
        for c in s.get("characters", []):
            cid = c.get("id")
            if cid not in chars:
                E.append(f"{sid}: character «{cid}» not declared")
                continue
            char_shots.setdefault(cid, []).append(sid)
            states = chars[cid].get("states")
            if states and c.get("state") not in states:
                E.append(f"{sid}: {cid} in state «{c.get('state')}», allowed {states}")
            role = chars[cid].get("role", "") + " " + chars[cid].get("role_text", "")
            vis = f"{c.get('state', '')} {c.get('action', '')}"
            for x, y in OPPOSITES:
                for A, B, what in ((x, y, said), (y, x, said), (x, y, role), (y, x, role)):
                    hv, hs = has(A, vis), has(B, what)
                    if hv and hs and "contradiction" not in ack:
                        src = "the line" if what is said else f"{cid}'s role"
                        W.append(f"{sid}: {cid} is shown {hv} while {src} says {hs}: does the image support it?")
            if tech in ("talking_native",) and c.get("speaks", True):
                speakers.setdefault(cid, []).append(sid)
        for x, y in OPPOSITES:  # scene-level (no character): shown vs said
            if not s.get("characters"):
                hv, hs = has(x, shown), has(y, said)
                hv2, hs2 = has(y, shown), has(x, said)
                if ((hv and hs) or (hv2 and hs2)) and "contradiction" not in ack:
                    W.append(f"{sid}: the image shows {hv or hv2} while the line says {hs or hs2}")
        allp = " ".join(v for v in prompt.values() if isinstance(v, str))
        positive = re.sub(NEG, " ", allp, flags=re.I)  # drop "no signs, no logos…" before looking for text requests
        if re.search(TEXTY, positive, re.I) and "text" not in ack:
            W.append(f"{sid}: the prompt asks for {sorted(set(m.lower() for m in re.findall(TEXTY, positive, re.I)))}: "
                     "AI letters come out garbled; compose text in code and add 'no readable text'")
        elif (prompt.get("frame") or "").strip() and not prompt["frame"].lstrip().startswith("(") \
                and not re.search(NO_TEXT, prompt["frame"], re.I) and "text" not in ack:
            W.append(f"{sid}: add 'no readable text, no signs' to the prompt (models letter any surface)")
        if re.search(SWIM, allp, re.I):
            W.append(f"{sid}: swimwear words: refused as nsfw by some models (Lab); describe other clothing")
        if drawn and re.search(PHOTO, allp, re.I) and "style" not in ack:
            W.append(f"{sid}: photographic words {sorted(set(re.findall(PHOTO, allp, re.I)))} in a drawn look")
        if look and not drawn and re.search(DRAWN, allp, re.I) and "style" not in ack:
            W.append(f"{sid}: drawing words {sorted(set(re.findall(DRAWN, allp, re.I)))} in a live-action look")
        model = s.get("model") or {}
        clip = model.get("clip")
        if TECH[tech][1] is not None and tech not in ("still_motion",) and not clip:
            E.append(f"{sid}: no model.clip")
        if clip and clip.startswith("kling") and s.get("audio") == "native" and lang != "en":
            W.append(f"{sid}: Kling speaking {lang}: Lab heard wrong words; use wan3_0 / seedance / veo")
        if tech == "motion" and not s.get("motion_scenes"):
            E.append(f"{sid}: technique motion needs `motion_scenes` (scene ids in motion.json)")
        fb = s.get("fallback")
        if fb and fb not in TECH:
            E.append(f"{sid}: fallback «{fb}» is not a technique")
        elif fb == "still_motion" and tech in CODE_TECH:
            W.append(f"{sid}: a {tech} shot needs no fallback")
        if fact.get("is_factual") and tech not in CODE_TECH and not s.get("label") and not fact.get("global_label") \
                and "label" not in ack:
            W.append(f"{sid}: AI recreation in a factual video without a `label` (e.g. \"Recreación\")")
        if cat is not None:
            for kind in ("frame", "clip", "fix"):
                m = model.get(kind)
                if not m:
                    continue
                if m not in cat:
                    E.append(f"{sid}: model {kind} «{m}» not in catalog.json (re-list models or fix the id)")
                    continue
                if kind == "clip":
                    roles = set(cat[m].get("roles", []))
                    for alts in TECH[tech][1] or []:
                        if not roles & set(alts):
                            E.append(f"{sid}: {m} offers {sorted(roles) or 'no media inputs'}; {tech} needs one of {alts}")
                    if s.get("audio") == "native" and not cat[m].get("native_audio"):
                        E.append(f"{sid}: {m} has no native audio")
                    d = cat[m].get("durations")
                    sec = s.get("seconds")
                    if d and sec:
                        lo, hi = d[0], d[1]
                        if (lo and sec < lo) or (hi and sec > hi):
                            E.append(f"{sid}: {sec}s outside {m} range {lo}-{hi}s")
    for pid in pieces:
        if pid not in used_pieces:
            E.append(f"piece {pid} is not played under any shot")
    for cid, sl in char_shots.items():
        if len(sl) >= 2 and not chars[cid].get("role"):
            E.append(f"{cid} appears in {sl}: give it a `role` and its `states`")
    for cid, sl in speakers.items():
        if len(sl) >= 2:
            W.append(f"{cid} speaks with native audio in {sl}: each clip invents a new voice (Lab 0.36-0.68 between "
                     "clips); use TTS + audio_references (wan3_0) for one voice")
    mpath = a.motion or ((plan.get("style") or {}).get("motion") or {}).get("spec")
    if mpath:
        mfile = mpath if os.path.isabs(mpath) or a.motion else os.path.join(os.path.dirname(os.path.abspath(a.plan)), mpath)
        if os.path.exists(mfile):
            check_motion(plan, json.load(open(mfile, encoding="utf-8")), E, W)
        elif any(s.get("technique") == "motion" or s.get("motion_scenes") for s in shots):
            W.append(f"motion spec {mpath} not written yet: write it before the estimate (references/motion.md)")
    jobs = derive_jobs(plan, a) if a.write_jobs else plan.get("jobs", [])
    if a.write_jobs:
        plan["jobs"] = jobs
        json.dump(plan, open(a.plan, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    res = {"errors": E, "warnings": W, "shots": len(shots), "pieces": len(pieces), "jobs": len(jobs)}
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        for e in E:
            print("ERROR", e)
        for w in W:
            print("WARN ", w)
        print(f"{len(shots)} shots, {len(pieces)} pieces, {len(jobs)} jobs" + (" (written)" if a.write_jobs else "")
              + (" — OK" if not E else " — FIX THE ERRORS"))
    sys.exit(1 if E else 0)


def _norm(w):
    w = unicodedata.normalize("NFD", w.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in w if unicodedata.category(c) != "Mn"))


MOTION_TYPES = {"text", "number", "card", "stamp", "pill", "badge", "icon", "image", "brackets", "line", "bars", "form",
                "comment", "scrim", "group", "svg", "script"}
THEME_PRESETS = {"viral", "neon", "blueprint", "ember", "acid"}


def check_motion(plan, m, E, W):
    """Static checks of motion.json against the script (timing and layout are checked by the producer's
    motion_render.js --check, once the voice exists)."""
    said = [[_norm(x) for x in p["text"].split()] for p in plan.get("voice", {}).get("pieces", [])]
    pieces = {p["id"]: [_norm(x) for x in p["text"].split()] for p in plan.get("voice", {}).get("pieces", [])}
    scenes = {sc.get("id"): sc for sc in m.get("scenes", [])}
    shots = {s["id"]: s for s in plan.get("shots", [])}
    for s in plan.get("shots", []):
        for sc in s.get("motion_scenes", []) or []:
            if sc not in scenes:
                E.append(f"{s['id']}: motion scene {sc} is not in motion.json")
    for sid, sc in scenes.items():
        for ref in [sc.get("shot")] + list(sc.get("shots") or []):
            if ref and ref not in shots:
                E.append(f"motion {sid}: shot {ref} is not in the plan")
        bg = (sc.get("bg") or {}).get("type", "none")
        sh = [shots.get(x) for x in [sc.get("shot")] + list(sc.get("shots") or []) if x in shots] + \
             [x for x in shots.values() if sid in (x.get("motion_scenes") or [])]
        if bg in ("none", "video") and sh and all(x.get("technique") == "motion" for x in sh):
            W.append(f"motion {sid}: no background and its shot is not generated: the picture would be black")

    def anchors(o, where):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("at", "until", "from", "to", "press_at") or (k == "punch" and isinstance(v, list)):
                    for a in (v if isinstance(v, list) else [v]):
                        ph = a if isinstance(a, str) and not re.match(r"^-?[\d.]+$|^(start|end)$", a) else \
                            (a.get("say") or a.get("word")) if isinstance(a, dict) else None
                        if ph:
                            toks = [_norm(x) for x in str(ph).split() if _norm(x)]
                            pool = [pieces[a["piece"]]] if isinstance(a, dict) and a.get("piece") in pieces else said
                            if not any(any(t[i:i + len(toks)] == toks for i in range(len(t))) for t in pool):
                                E.append(f"motion {where}: anchor «{ph}» is not in the script")
                if k in ("layers", "children") and isinstance(v, list):
                    for L in v:
                        if isinstance(L, dict) and L.get("type", "text") not in MOTION_TYPES:
                            E.append(f"motion {where}.{L.get('id', '?')}: unknown layer type «{L.get('type')}»")
                if k == "text" and isinstance(v, str) and o.get("type", "text") == "text" and o.get("style", "headline") in ("headline", "title"):
                    n = len(re.sub(r"[*~^|]", " ", v).split())
                    if n > 7:
                        W.append(f"motion {where}: headline of {n} words; viral screens hold 2-6 words (the caption carries the rest)")
                anchors(v, f"{where}.{o.get('id', k)}" if k in ("layers", "children") else where)
        elif isinstance(o, list):
            for i, x in enumerate(o):
                anchors(x, f"{where}[{x.get('id', i) if isinstance(x, dict) else i}]")
    for sid, sc in scenes.items():
        anchors(sc, sid)
    anchors({"layers": m.get("global_layers", [])}, "global")
    preset = (m.get("theme") or {}).get("preset")
    if preset and preset not in THEME_PRESETS:
        E.append(f"motion theme: unknown preset «{preset}» ({', '.join(sorted(THEME_PRESETS))})")
    check_variety(scenes, W)


def check_variety(scenes, W):
    """Stock pieces on every screen make every explainer look alike: ask for drawn ideas and varied screens."""
    def kinds(sc):
        out = []
        def walk(ls):
            for L in ls or []:
                if isinstance(L, dict):
                    out.append(L.get("type", "text"))
                    walk(L.get("children"))
        walk(sc.get("layers"))
        return out
    web = [(sid, kinds(sc)) for sid, sc in scenes.items() if (sc.get("bg") or {}).get("type", "none") not in ("none", "video")]
    if len(web) < 3:
        return
    drawn = [sid for sid, k in web if {"svg", "script"} & set(k)]
    if not drawn:
        W.append(f"motion: none of the {len(web)} web scenes draws its idea (svg or script layer); "
                 "built only from text, pills, cards and icons, it looks like every other explainer (motion.md: Draw the idea)")
    pills = [sid for sid, k in web if "pill" in k]
    if len(pills) > max(2, len(web) // 3):
        W.append(f"motion: pills in {len(pills)} scenes ({', '.join(pills)}); keep them for real lists, show the rest")
    sig = [frozenset(set(k) - {"text", "scrim", "group"}) for _, k in web]
    for i in range(len(sig) - 2):
        if sig[i] and sig[i] == sig[i + 1] == sig[i + 2]:
            W.append(f"motion: scenes {', '.join(sid for sid, _ in web[i:i + 3])} are built the same way "
                     f"({', '.join(sorted(sig[i]))}); vary the screen")
            break


def derive_jobs(plan, a):
    jobs = []
    for c in plan.get("characters", []):
        if not c.get("ref") and c.get("generate", True):
            jobs.append({"id": f"CAST-{c['id']}", "phase": "refs", "model": c.get("casting_model", "nano_banana_2"),
                         "settings": "2k image", "count": c.get("takes", a.casting_takes)})
    for l in plan.get("locations", []):
        if not l.get("ref") and l.get("plate"):
            jobs.append({"id": f"LOC-{l['id']}", "phase": "refs", "model": l.get("model", "seedream_5_5"),
                         "settings": "2k image", "count": 1})
    for s in plan.get("shots", []):
        tech, m, sid = s.get("technique"), s.get("model") or {}, s["id"]
        st = s.get("settings") or {}
        if TECH.get(tech, (False, None))[0] and not s.get("frame_from"):
            n = 2 if tech == "start_end" and not s.get("end_frame_from") else 1
            jobs.append({"id": f"{sid}-frame", "phase": "frames", "model": m.get("frame", "nano_banana_2"),
                         "settings": st.get("frame", "2k image"), "count": n})
        clip = m.get("clip")
        if clip and tech not in CODE_TECH + ("still_motion",):
            sec = s.get("seconds", 5)
            if s.get("draft"):
                jobs.append({"id": f"{sid}-draft", "phase": "clips", "model": clip, "settings": "draft 480p,audio",
                             "seconds": sec, "count": s.get("drafts", a.drafts)})
                jobs.append({"id": f"{sid}-final", "phase": "fix", "model": clip,
                             "settings": "finalize draft (always billed as 1080p)", "seconds": sec, "count": 1})
            else:
                jobs.append({"id": f"{sid}-clip", "phase": "clips", "model": clip, "settings": st.get("clip", ""),
                             "seconds": sec, "count": 1})
        if tech == "talking_lipsync":
            jobs.append({"id": f"{sid}-lipsync", "phase": "fix", "model": m.get("fix", "sync_so"), "settings": "lipsync",
                         "seconds": s.get("seconds", 5), "count": 1})
    # audio is priced like any other job
    v, mu = plan.get("voice") or {}, plan.get("music") or {}
    if v.get("mode") == "tts":
        model, st = v.get("model", "text2speech_v2"), v.get("variant", "elevenlabs")
        if not v.get("voice_id") or v["voice_id"].startswith("("):
            jobs.append({"id": "VOICE-try", "phase": "audio", "model": model, "settings": f"{st},one line",
                         "count": v.get("candidates", 3)})
        jobs.append({"id": "VOICE", "phase": "audio", "model": model, "settings": f"{st},whole script", "count": 1})
    if mu.get("mode") == "generate":
        secs = math.ceil(mu.get("seconds") or (plan.get("brief") or {}).get("duration_s") or 30)
        jobs.append({"id": "MUSIC", "phase": "audio", "model": mu.get("model", "elevenlabs_music_v2_5"),
                     "settings": "instrumental", "seconds": secs, "count": 1})
    return jobs


if __name__ == "__main__":
    main()
