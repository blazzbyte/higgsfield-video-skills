#!/usr/bin/env python3
"""Write casting prompts from a structured cast sheet, and refuse look-alikes in the same scene.

  cast_prompt.py cast.json [--out prompts.json] [--json]

cast.json:
{"look": "doc_realism",                       # or give "picture_words" for drawn / 3D looks
 "characters": [{
   "id": "ethan", "name": "Ethan", "role_noun": "the patient", "person": "a man", "age": "early thirties",
   "demeanour": "ordinary and tired",
   "anchors": {"hair": "short messy dark brown hair", "facial_hair": "light stubble", "marks": "faint dark circles",
               "build": "slim", "glasses": ""},
   "strong_anchor": "messy dark brown hair",
   "wardrobe": "a plain white crew-neck t-shirt",
   "framing": "medium close-up", "pose": "sits on the edge of an examination table",
   "first_location": {"place": "a small public clinic", "details": "pale green walls, a paper sheet on the table",
                      "light": "cool fluorescent light from above mixed with grey daylight from a window on the left"},
   "gaze": "looks slightly off-camera, waiting",
   "later": [{"id": "street", "place": "under a bus-stop shelter on a city street at dusk", "details": "light drizzle",
              "light": "sodium street lights and blurred headlights behind him",
              "action": "He stands holding a small plain paper bag, looking down the street",
              "wardrobe_add": "a dark grey zip jacket over it", "framing": "medium shot"}]}],
 "scenes": [["ethan", "doctor"]]}               # characters that appear together: line-up check

Prompts written: "casting" (born in the first location; identity reference for everything after), "studio_face"
(optional neutral start), and one "carry_<id>" per later location. The carry prompts NEVER describe the face in
words: they point at the reference and name what must stay.
Line-up rule: two characters in one scene differ in at least 2 anchors (man/woman, age band, hair, facial hair or
glasses, build). `later[].action` is a full sentence ("He stands holding…"). Exit 1 on a look-alike pair or a forbidden request (real-person likeness).
"""
import argparse, json, re, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

LIVE_TAIL = ("35mm lens at eye level, natural skin texture with pores and slight redness, no makeup, documentary "
             "photograph")
EXCLUDE = "No text, no signs, no posters, no logos."
COLOURS = ["black", "dark brown", "brown", "light brown", "auburn", "red", "ginger", "blond", "blonde", "grey", "gray",
           "white", "silver", "dyed", "pink", "blue", "negro", "castaño", "rubio", "pelirrojo", "canoso"]
LENGTHS = ["bald", "shaved", "buzz", "short", "chin-length", "shoulder-length", "medium", "long", "ponytail", "bun",
           "braids", "curly", "wavy", "straight", "afro", "locs"]


def tokens(s, vocab):
    s = (s or "").lower()
    return {v for v in vocab if re.search(r"\b" + re.escape(v) + r"\b", s)}


def age_band(s):
    s = (s or "").lower()
    m = re.search(r"(\d{2})", s)
    if m:
        return int(m.group(1)) // 10
    for k, v in {"teen": 1, "twenties": 2, "thirties": 3, "forties": 4, "fifties": 5, "sixties": 6, "seventies": 7,
                 "eighties": 8, "child": 0}.items():
        if k in s:
            return v
    return None


def facial(c):
    a = c.get("anchors", {})
    f = (a.get("facial_hair") or "").lower()
    kind = "beard" if "beard" in f else "moustache" if "moustache" in f or "mustache" in f else \
        "stubble" if "stubble" in f else "clean" if f in ("", "clean-shaven", "none") else f
    return (kind, bool(a.get("glasses")))


def differences(c1, c2):
    a1, a2 = c1.get("anchors", {}), c2.get("anchors", {})
    d = []
    if pron(c1)[0] != pron(c2)[0] and "their" not in (pron(c1)[0], pron(c2)[0]):
        d.append("person")
    b1, b2 = age_band(c1.get("age")), age_band(c2.get("age"))
    if b1 is not None and b2 is not None and b1 != b2:
        d.append("age")
    h1 = tokens(a1.get("hair"), COLOURS) | tokens(a1.get("hair"), LENGTHS)
    h2 = tokens(a2.get("hair"), COLOURS) | tokens(a2.get("hair"), LENGTHS)
    if h1 != h2:
        d.append("hair")
    if facial(c1) != facial(c2):
        d.append("facial hair/glasses")
    if (a1.get("build") or "").lower() != (a2.get("build") or "").lower():
        d.append("build")
    return d


def pron(c):
    p = (c.get("person") or "").lower()
    if p.startswith(("a man", "a boy", "an old man", "a young man")):
        return "his", "He"
    if p.startswith(("a woman", "a girl", "an old woman", "a young woman")):
        return "her", "She"
    return "their", "They"


def anchors_text(c):
    a = c.get("anchors", {})
    parts = [a.get("hair"), a.get("facial_hair"), a.get("marks"), a.get("glasses")]
    return ", ".join(p for p in parts if p)


def casting_prompt(c, tail, picture_words):
    loc = c.get("first_location", {})
    poss, subj = pron(c)
    who = f"{c.get('role_noun', 'the person')}, {c['name']}" if c.get("name") else c.get("role_noun", "the person")
    head = f"{picture_words}. " if picture_words else ""
    s = f"{head}{c.get('framing', 'medium shot').capitalize()} of {who}, {c.get('person', 'a person')} in {poss} {c.get('age', 'thirties')}"
    if c.get("demeanour"):
        s += f", {c['demeanour']}"
    s += f": {anchors_text(c)}, {c.get('wardrobe', '')}."
    s += f" {subj} {c.get('pose', 'stands')} in {loc.get('place', 'the location')}"
    for k in ("details", "light"):
        if loc.get(k):
            s += f", {loc[k]}"
    s += "."
    if c.get("gaze"):
        s += f" {subj} {c['gaze']}."
    if tail:
        s += f" {tail}."
    return re.sub(r"\s+", " ", s + " " + EXCLUDE).replace(", .", ".").replace(",,", ",")


def studio_prompt(c, tail):
    return (f"Front view, face close-up of {c.get('person', 'a person')} in {pron(c)[0]} {c.get('age', 'thirties')}, "
            f"{anchors_text(c)}, neutral expression, seamless light grey studio backdrop, soft even light on both "
            f"sides of the face, gaze on the lens. {tail}. {EXCLUDE}")


def carry_prompt(c, later, picture_words, tail):
    keep = ["same face", "same " + (c.get("anchors", {}).get("hair") or "hair")]
    for k in ("facial_hair", "glasses"):
        if c.get("anchors", {}).get(k):
            keep.append("same " + c["anchors"][k])
    wardrobe = "same " + re.sub(r"^(an?|the)\s+", "", c.get("wardrobe", "clothes"))
    if later.get("wardrobe_add"):
        wardrobe += f", now with {later['wardrobe_add']}"
    if later.get("wardrobe"):
        wardrobe = f"now wearing {later['wardrobe']}"
    person = (c.get("person") or "person").replace("a ", "", 1)
    head = f"{picture_words}. " if picture_words else ""
    s = f"{head}The same {person} as in the reference image ({', '.join(keep)}; {wardrobe}). "
    s += f"{later.get('framing', 'medium shot').capitalize()}, {later.get('place', '')}"
    for k in ("details", "light"):
        if later.get(k):
            s += f", {later[k]}"
    s += f". {later.get('action', pron(c)[1] + ' stands there')}."
    if tail:
        s += f" {tail.replace('natural skin texture with pores and slight redness, no makeup, ', 'natural skin texture, ')}."
    return re.sub(r"\s+", " ", s + " No readable text anywhere, no signs, no logos.").replace("..", ".")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cast")
    ap.add_argument("--out")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    cast = json.load(open(a.cast, encoding="utf-8"))
    look = cast.get("look", "doc_realism")
    drawn = bool(cast.get("picture_words")) and not look.startswith(("doc", "phone", "cinematic", "bright", "speculative", "retro"))
    tail = "" if drawn else cast.get("realism_tail", LIVE_TAIL)
    pw = cast.get("picture_words", "") if drawn else ""
    errors, warns, out = [], [], {}
    chars = {c["id"]: c for c in cast["characters"]}
    for c in cast["characters"]:
        cid = c["id"]
        if c.get("looks_like") or c.get("celebrity"):
            errors.append(f"{cid}: likeness of a real person is not allowed; describe traits instead")
        if age_band(c.get("age")) in (0, 1):
            warns.append(f"{cid}: a minor: keep every scene safe and non-intimate")
        if not c.get("first_location"):
            warns.append(f"{cid}: no first_location: the casting frame will be generic (cast IN the story's first place)")
        missing = [k for k in ("hair", "build") if not c.get("anchors", {}).get(k)]
        if missing:
            warns.append(f"{cid}: anchors missing {missing}: the line-up check is weaker")
        if re.search(r"\b(shirt|top|dress)\b", c.get("wardrobe", "")) and not re.search(
                r"crew|v-neck|button|polo|t-shirt|tee|blouse|sleeve|collar|tank|knit|hoodie", c.get("wardrobe", "")):
            warns.append(f"{cid}: wardrobe «{c.get('wardrobe')}» is vague (Lab: 'shirt' became a t-shirt on one "
                         "model and a button shirt on another): name the cut")
        p = {"casting": casting_prompt(c, tail, pw), "studio_face": None if drawn else studio_prompt(c, tail)}
        for later in c.get("later", []):
            p[f"carry_{later['id']}"] = carry_prompt(c, later, pw, tail)
        out[cid] = p
    for scene in cast.get("scenes", []):
        for i in range(len(scene)):
            for j in range(i + 1, len(scene)):
                x, y = chars.get(scene[i]), chars.get(scene[j])
                if not x or not y:
                    errors.append(f"scene {scene}: unknown character")
                    continue
                d = differences(x, y)
                if len(d) < 2:
                    errors.append(f"line-up: {x['id']} and {y['id']} differ only in {d or 'nothing'}; change one more "
                                  "anchor (hair cut or colour, facial hair, glasses, build or age)")
                sa, sb = (x.get("strong_anchor") or "").lower(), (y.get("strong_anchor") or "").lower()
                if sa and sa == sb:
                    warns.append(f"line-up: {x['id']} and {y['id']} share the strong anchor «{sa}»")
    if a.out:
        json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if a.json:
        print(json.dumps({"prompts": out, "errors": errors, "warnings": warns}, ensure_ascii=False, indent=1))
    else:
        for cid, p in out.items():
            print(f"## {cid}")
            for k, v in p.items():
                if v:
                    print(f"[{k}]\n{v}\n")
        for e in errors:
            print("ERROR", e)
        for w in warns:
            print("WARN ", w)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
