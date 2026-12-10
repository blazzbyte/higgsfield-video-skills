#!/usr/bin/env python3
"""Word-by-word captions from the real voice timings, kept inside the platform safe zone and off faces.

  captions.py timeline.json --out captions.ass [--plan plan.json] [--faces faces.json] [--max-chars 22] [--srt out.srt]
              [--size 0.036] [--y 0.70] [--y-alt 0.22] [--font Inter] [--highlight FFD400] [--keyword 4FD1FF]

Writes an ASS file (burned by overlay.py through libass) and OUT.boxes.json: every caption event with its real
text box measured with the same font, so the layout can be checked frame by frame.
  * Groups break at sentence ends, piece changes and --max-chars (a group never mixes two sentences).
  * The word being spoken is highlighted; plan captions.keywords get the accent colour.
  * faces.json (face_tools.py boxes on the assembled video): a group that would cover a face moves to --y-alt.
  * Safe zone (9:16 social apps): x 6-88 %, y 12-80 % of the frame. Anything outside fails.
  * Shots with a `label` in the timeline (e.g. "Recreación con IA") get a small top-left label for their duration.
Exit 1 when a box leaves the safe zone or still covers a face.
"""
import argparse, json, re, subprocess, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

SAFE = (0.06, 0.12, 0.88, 0.80)


def font_file(family, bold=True):
    q = f"{family}:style={'Bold' if bold else 'Regular'}"
    try:
        out = subprocess.run(["fc-match", "-f", "%{family[0]}|%{file}", q], capture_output=True, text=True).stdout
    except OSError:  # no fontconfig (Windows): libass finds the font itself, widths are estimated
        return family, ""
    fam, path = (out.split("|") + [""])[:2]
    return fam or family, path


def ass_time(f, fps):
    t = max(0.0, f / fps)
    h, m = int(t // 3600), int(t % 3600 // 60)
    s = t - 3600 * h - 60 * m
    return f"{h}:{m:02d}:{s:05.2f}"


def bgr(hexrgb):
    h = hexrgb.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}&".upper()


def overlap(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("timeline")
    ap.add_argument("--out", default="captions.ass")
    ap.add_argument("--plan")
    ap.add_argument("--faces")
    ap.add_argument("--max-chars", type=int)
    ap.add_argument("--size", type=float, default=0.036, help="font size as a fraction of the height")
    ap.add_argument("--y", type=float, default=0.70)
    ap.add_argument("--y-alt", type=float, default=0.22)
    ap.add_argument("--font", default="Inter")
    ap.add_argument("--highlight", default="FFD400")
    ap.add_argument("--keyword", default="4FD1FF")
    ap.add_argument("--hold", type=float, default=0.25, help="seconds a group stays after its last word")
    ap.add_argument("--srt", help="also write plain SRT subtitles (one cue per caption group)")
    a = ap.parse_args()
    tl = json.load(open(a.timeline, encoding="utf-8"))
    plan = json.load(open(a.plan, encoding="utf-8")) if a.plan else {}
    cap = plan.get("captions", {})
    if cap.get("mode") == "none":
        sys.exit("plan.captions.mode is none")
    keywords = {re.sub(r"\W", "", k.lower()) for k in cap.get("keywords", [])}
    max_chars = a.max_chars or cap.get("max_chars", 22)
    fps, W, H = tl["fps"], tl.get("width", 1080), tl.get("height", 1920)
    fam, path = font_file(a.font)
    size = round(a.size * H)
    try:
        from PIL import ImageFont
        pil = ImageFont.truetype(path, size)
        width = lambda s: pil.getlength(s)
    except Exception:
        width = lambda s: 0.55 * size * len(s)
    words = tl["words"]
    groups, cur = [], []
    for i, w in enumerate(words):
        txt = " ".join(x["w"] for x in cur + [w])
        new_piece = cur and cur[-1]["piece"] != w["piece"]
        if cur and (new_piece or len(txt) > max_chars or width(txt) > 0.74 * W):
            groups.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.!?…]$", w["w"]):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    faces = json.load(open(a.faces, encoding="utf-8")) if a.faces else None
    events, boxes, probs = [], [], []
    for gi, g in enumerate(groups):
        g0 = g[0]["f0"]
        g1 = g[-1]["f1"] + a.hold * fps
        if gi + 1 < len(groups):
            g1 = min(g1, groups[gi + 1][0]["f0"])
        text = " ".join(x["w"] for x in g)
        tw = width(text)
        bh = size * 1.3
        y = a.y
        def box_at(yc):
            return [round((W - tw) / 2 / W - 0.01, 4), round((yc * H - bh / 2) / H, 4),
                    round((W + tw) / 2 / W + 0.01, 4), round((yc * H + bh / 2) / H, 4)]
        bx = box_at(y)
        covered = 0.0
        if faces:
            fr = [f for f in faces["frames"] if g0 / fps - 0.1 <= f["t"] <= g1 / fps + 0.1]
            cov = lambda b: max((overlap(b, fb) for f in fr for fb in f["faces"]), default=0.0)
            covered = cov(bx)
            if covered > 0:
                alt = box_at(a.y_alt)
                if cov(alt) < covered:
                    y, bx, covered = a.y_alt, alt, cov(alt)
            if covered > 0:
                probs.append(f"«{text}» covers a face ({covered:.4f} of the frame) at {g0 / fps:.2f}s")
        if bx[0] < SAFE[0] or bx[2] > SAFE[2] or bx[1] < SAFE[1] or bx[3] > SAFE[3]:
            probs.append(f"«{text}» leaves the safe zone: {bx}")
        boxes.append({"t0": round(g0 / fps, 3), "t1": round(g1 / fps, 3), "text": text, "box": bx, "kind": "caption",
                      "moved_for_face": y != a.y})
        px, py = W // 2, round(y * H)
        for k, w in enumerate(g):
            e0 = g0 if k == 0 else w["f0"]
            e1 = g[k + 1]["f0"] if k + 1 < len(g) else g1
            parts = []
            for j, x in enumerate(g):
                kw = re.sub(r"\W", "", x["w"].lower()) in keywords
                t = x["w"].replace("{", "(").replace("}", ")")
                if j == k:
                    parts.append(f"{{\\c{bgr(a.highlight)}\\fscx108\\fscy108}}{t}{{\\r}}")
                elif kw:
                    parts.append(f"{{\\c{bgr(a.keyword)}}}{t}{{\\r}}")
                else:
                    parts.append(t)
            events.append(f"Dialogue: 0,{ass_time(e0, fps)},{ass_time(e1, fps)},Cap,,0,0,0,,{{\\pos({px},{py})}}"
                          + " ".join(parts))
    lsize = round(0.017 * H)
    for s in tl["shots"]:
        if s.get("label"):
            lx, ly = round(0.07 * W), round(0.13 * H)
            events.append(f"Dialogue: 1,{ass_time(s['f0'], fps)},{ass_time(s['f1'], fps)},Label,,0,0,0,,"
                          f"{{\\pos({lx},{ly})}}{s['label']}")
            boxes.append({"t0": round(s["f0"] / fps, 3), "t1": round(s["f1"] / fps, 3), "text": s["label"],
                          "box": [0.07, 0.13, round(0.07 + width(s["label"]) * lsize / size / W, 4),
                                  round(0.13 + 1.3 * lsize / H, 4)], "kind": "label"})
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{fam},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{max(2, size // 14)},{max(1, size // 30)},5,0,0,0,1
Style: Label,{fam},{lsize},&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,3,{max(2, lsize // 6)},0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    open(a.out, "w", encoding="utf-8").write(head + "\n".join(events) + "\n")
    if a.srt:
        st = lambda f: "%02d:%02d:%02d,%03d" % (f / fps // 3600, f / fps % 3600 // 60, f / fps % 60, round(f / fps % 1 * 1000) % 1000)
        cues = []
        for gi, g in enumerate(groups):
            e1 = min(g[-1]["f1"] + a.hold * fps, groups[gi + 1][0]["f0"]) if gi + 1 < len(groups) else g[-1]["f1"] + a.hold * fps
            cues.append(f"{gi + 1}\n{st(g[0]['f0'])} --> {st(e1)}\n{' '.join(x['w'] for x in g)}\n")
        open(a.srt, "w", encoding="utf-8").write("\n".join(cues))
    bpath = re.sub(r"\.ass$", "", a.out) + ".boxes.json"
    json.dump({"width": W, "height": H, "fps": fps, "font": fam, "size": size, "safe": SAFE, "events": boxes,
               "problems": probs}, open(bpath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(groups)} caption groups, {len(events)} events, font {fam} {size}px → {a.out}, {bpath}")
    moved = sum(b.get("moved_for_face", False) for b in boxes)
    if moved:
        print(f"{moved} groups moved up to keep faces clear")
    for p in probs:
        print("PROBLEM", p)
    sys.exit(1 if probs else 0)


if __name__ == "__main__":
    main()
