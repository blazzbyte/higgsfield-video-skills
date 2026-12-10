#!/usr/bin/env python3
"""Lock the edit around the REAL voice: place each voice piece whole, then put every cut between words.

  timeline.py plan.json words.json --out timeline.json [--fps 30] [--min-gap 0.2] [--max-gap 0.9]
              [--min-shot-f 20] [--margin-f 12] [--hold-end 1.0] [--pre-roll-f 4]

words.json: what voice.py split writes (or speech_check --words-out for a native-audio take), one entry per piece:
  [{"id": "A", "file": "voice/A.mp3", "words": [{"w": "Ethan", "start": 0.05, "end": 0.41}, ...]}, ...]
Placement: each piece starts at its plan target_s when it can, never closer than --min-gap to the previous piece
and never further than --max-gap (a piece may override with "max_gap_s"). The search shifts pieces inside those
limits to keep every shot >= --min-shot-f frames. A piece is NEVER split, sped up or stretched.
Cuts come from shots[].starts_at:
  {"piece": "C", "word": "Radar", "nth": 1}      in the silence before that word (the middle of the gap)
  {"piece": "D", "at": "start"|"end", "offset_f": -4}
  {"after_shot": "SH11", "frames": 75}            {"at_s": 12.5}
The first shot starts at frame 0. Total length: brief.duration_s when duration_mode is "exact"; otherwise the end of
the speech + --hold-end seconds, which must not exceed duration_s.
Writes timeline.json (pieces with frame placement and file offsets, shots with frames and the seconds each clip
must have including --margin-f on both sides, absolute word frames) and exits 1 when a rule is broken.
"""
import argparse, json, math, re, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

CODE_TECH = ("motion", "code_graphic", "stock")


def norm(w):
    return re.sub(r"[^\w]", "", w.lower())


def load(a):
    plan = json.load(open(a.plan, encoding="utf-8"))
    wl = json.load(open(a.words, encoding="utf-8"))
    wl = {e["id"]: e for e in (wl if isinstance(wl, list) else wl.get("pieces", []))}
    return plan, wl


def build(plan, wl, starts, a):
    """starts: dict piece -> start frame of its first word. Returns the timeline (no validation)."""
    fps = a.fps
    order = [p["id"] for p in plan["voice"]["pieces"]]
    W, P = {}, []
    for pid in order:
        ws = wl[pid]["words"]
        t0 = ws[0]["start"]
        S = starts[pid]
        W[pid] = [{"piece": pid, "w": w["w"], "f0": S + (w["start"] - t0) * fps, "f1": S + (w["end"] - t0) * fps}
                  for w in ws]
        P.append({"id": pid, "file": wl[pid].get("file"), "speech_f0": round(S, 2), "speech_f1": round(W[pid][-1]["f1"], 2),
                  "file_start_s": round(S / fps - t0, 4), "trim_end_s": round(ws[-1]["end"] + a.tail_s, 3)})
    allw = [w for pid in order for w in W[pid]]
    cuts = {}
    shots = plan["shots"]
    for i, s in enumerate(shots):
        st = s.get("starts_at") or {}
        if i == 0:
            c = 0
        elif "at_s" in st:
            c = round(st["at_s"] * fps)
        elif "after_shot" in st:
            c = cuts[st["after_shot"]] + int(st.get("frames", 0))
        elif st.get("piece") in W and st.get("word"):
            ws = W[st["piece"]]
            hits = [k for k, w in enumerate(ws) if norm(w["w"]) == norm(st["word"])]
            k = hits[min(len(hits), int(st.get("nth", 1))) - 1] if hits else None
            if k is None:
                raise SystemExit(f"{s['id']}: word «{st['word']}» not found in piece {st['piece']}")
            if k == 0:
                c = math.floor(ws[0]["f0"]) - a.pre_roll_f
            else:
                c = round((ws[k - 1]["f1"] + ws[k]["f0"]) / 2)
        elif st.get("piece") in W:
            ws = W[st["piece"]]
            base = ws[0]["f0"] if st.get("at", "start") == "start" else ws[-1]["f1"]
            c = round(base + st.get("offset_f", -a.pre_roll_f if st.get("at", "start") == "start" else 0))
        else:
            raise SystemExit(f"{s['id']}: cannot place the cut (starts_at={st})")
        cuts[s["id"]] = max(0, int(c))
    speech_end = max(w["f1"] for w in allw)
    b = plan.get("brief", {})
    if b.get("duration_mode") == "exact" and b.get("duration_s"):
        total = round(b["duration_s"] * fps)
    else:
        total = math.ceil(speech_end + a.hold_end * fps)
    out = []
    ids = [s["id"] for s in shots]
    for i, s in enumerate(shots):
        f0 = cuts[s["id"]]
        f1 = cuts[ids[i + 1]] if i + 1 < len(ids) else total
        words_in = [w["w"] for w in allw if f0 <= (w["f0"] + w["f1"]) / 2 < f1]
        need = math.ceil((f1 - f0 + 2 * a.margin_f) / fps * 10) / 10
        out.append({"id": s["id"], "f0": f0, "f1": f1, "frames": f1 - f0, "seconds": round((f1 - f0) / fps, 3),
                    "words": " ".join(words_in), "need_s": need, "planned_s": s.get("seconds"),
                    "piece": s.get("piece"), "label": s.get("label"),
                    "technique": s.get("technique")})
    return {"fps": fps, "width": b.get("width", 1080), "height": b.get("height", 1920), "total_frames": total,
            "pieces": P, "shots": out,
            "words": [{"piece": w["piece"], "w": w["w"], "f0": round(w["f0"], 2), "f1": round(w["f1"], 2)} for w in allw]}


def problems(tl, plan, wl, a):
    """Hard rule violations (exit 1) and warnings (clips to generate longer)."""
    pr, wa = [], []
    fps = a.fps
    shots = tl["shots"]
    if any(s2["f0"] <= s1["f0"] for s1, s2 in zip(shots, shots[1:])):
        pr.append("cuts are not in increasing order: check starts_at")
    for s in shots:
        if s["frames"] < a.min_shot_f:
            pr.append(f"{s['id']}: {s['frames']} frames (< {a.min_shot_f})")
        if s["f0"] and any(w["f0"] + 0.5 < s["f0"] < w["f1"] - 0.5 for w in tl["words"]):
            pr.append(f"{s['id']}: the cut at f{s['f0']} falls inside a word")
        if s.get("technique") in CODE_TECH:
            continue  # drawn in code to the exact length: no clip, no handles
        if s["planned_s"] and s["planned_s"] + 1e-6 < s["need_s"]:
            wa.append(f"{s['id']}: the plan generates {s['planned_s']}s; with margins the edit wants {s['need_s']}s "
                      f"(generate longer, or accept {s['seconds']}s with less handle)")
    b = plan.get("brief", {})
    last = max(w["f1"] for w in tl["words"])
    if b.get("duration_s") and last > b["duration_s"] * fps:
        pr.append(f"the voice ends at {last / fps:.2f}s, after the {b['duration_s']}s limit: shorten the script")
    if tl["total_frames"] < last:
        pr.append("the video ends before the voice")
    for pid, e in wl.items():
        ws = e["words"]
        gap = max((y["start"] - x["end"] for x, y in zip(ws, ws[1:]) if not re.search(r"[.!?…:;]$", x["w"])), default=0)
        if gap > 0.6:
            pr.append(f"{pid}: a {gap:.2f}s pause inside a sentence: the phrase must sound continuous (re-take it)")
    return pr, wa


def score(tl, plan, a, starts):
    sc = 0.0
    tgt = {p["id"]: p.get("target_s") for p in plan["voice"]["pieces"]}
    for pid, S in starts.items():
        if tgt.get(pid) is not None:
            sc += 0.5 * abs(S - tgt[pid] * a.fps)
    for s in tl["shots"]:
        sc += 20 * max(0, a.min_shot_f - s["frames"])
        if s["f0"] and any(w["f0"] + 0.5 < s["f0"] < w["f1"] - 0.5 for w in tl["words"]):
            sc += 500
    return sc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("words")
    ap.add_argument("--out", default="timeline.json")
    ap.add_argument("--fps", type=int)
    ap.add_argument("--min-gap", type=float, default=0.2)
    ap.add_argument("--max-gap", type=float, default=0.9)
    ap.add_argument("--min-shot-f", type=int, default=20)
    ap.add_argument("--margin-f", type=int, default=12)
    ap.add_argument("--hold-end", type=float, default=1.0)
    ap.add_argument("--pre-roll-f", type=int, default=4)
    ap.add_argument("--tail-s", type=float, default=0.15)
    a = ap.parse_args()
    plan, wl = load(a)
    a.fps = a.fps or plan.get("brief", {}).get("fps", 30)
    pieces = plan["voice"]["pieces"]
    missing = [p["id"] for p in pieces if p["id"] not in wl]
    if missing:
        sys.exit(f"no word timings for pieces {missing} (run voice.py split or speech_check --words-out)")
    dur = {p["id"]: (wl[p["id"]]["words"][-1]["end"] - wl[p["id"]]["words"][0]["start"]) * a.fps for p in pieces}

    def limits(i, prev_end):
        mx = pieces[i].get("max_gap_s", a.max_gap)
        return math.ceil(prev_end + a.min_gap * a.fps), math.floor(prev_end + mx * a.fps)

    # initial placement: as close to the targets as the gap limits allow
    starts, prev_end = {}, None
    for i, p in enumerate(pieces):
        t = p.get("target_s")
        if i == 0:
            S = round((t if t is not None else 0.3) * a.fps)
        else:
            lo, hi = limits(i, prev_end)
            S = min(max(round(t * a.fps) if t is not None else lo + round(0.2 * a.fps), lo), max(lo, hi))
        starts[p["id"]] = S
        prev_end = S + dur[p["id"]]
    # coordinate search: move one piece inside its gap window, the later pieces keep their gaps
    best = build(plan, wl, starts, a)
    best_sc = score(best, plan, a, starts)
    for _ in range(3):
        improved = False
        for i, p in enumerate(pieces):
            if i == 0:
                cands = range(max(0, starts[p["id"]] - 15), starts[p["id"]] + 16)
            else:
                prev = pieces[i - 1]["id"]
                lo, hi = limits(i, starts[prev] + dur[prev])
                cands = range(lo, max(lo, hi) + 1)
            for S in cands:
                trial = dict(starts)
                shift = S - trial[p["id"]]
                for q in pieces[i:]:
                    trial[q["id"]] += shift
                tl = build(plan, wl, trial, a)
                sc = score(tl, plan, a, trial)
                if sc < best_sc - 1e-9:
                    best, best_sc, starts, improved = tl, sc, trial, True
        if not improved:
            break
    pr, wa = problems(best, plan, wl, a)
    best.update({"ok": not pr, "problems": pr, "warnings": wa, "rules": {"min_gap": a.min_gap, "max_gap": a.max_gap,
                                                          "min_shot_f": a.min_shot_f, "margin_f": a.margin_f}})
    json.dump(best, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for x in best["pieces"]:
        print(f"  piece {x['id']:4} f{x['speech_f0']:>7}–f{x['speech_f1']:<8} file offset {x['file_start_s']:+.3f}s")
    for s in best["shots"]:
        flag = "  (code)" if s.get("technique") in CODE_TECH else \
            "" if not s["planned_s"] or s["planned_s"] >= s["need_s"] else f"  (generate ≥ {s['need_s']}s)"
        print(f"  {s['id']:6} f{s['f0']:>4}–f{s['f1']:<4} {s['frames']:>4} f  «{s['words']}»{flag}")
    print(f"total {best['total_frames']} frames ({best['total_frames'] / a.fps:.2f}s) →", a.out)
    print("TIMELINE:", "OK" if not pr else "PROBLEMS")
    for x in pr:
        print("  -", x)
    for x in wa:
        print("  warn:", x)
    sys.exit(0 if not pr else 1)


if __name__ == "__main__":
    main()
