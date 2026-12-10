#!/usr/bin/env python3
"""Turn the motion layer's sound cues into an SFX list for mix.py: the sound lands on the exact frame the
graphic does (stamp → impact, slide → whoosh, typing → keys, counter → ticks).

  cues_to_sfx.py motion.cues.json --map sfx_map.json --out sfx.json [--min-gap 0.12] [--max-per-s 3]

sfx_map.json (paths relative to the map file):
  {"whoosh": {"file": "audio/sfx/whoosh.mp3", "gain_db": -16},
   "pop":    {"file": "audio/sfx/pop.mp3", "gain_db": -20, "every": 1},
   "impact": {"file": "audio/sfx/impact.mp3", "gain_db": -8},
   "type":   {"file": "audio/sfx/type.mp3", "gain_db": -18},          # trimmed to the typing time
   "count":  {"file": "audio/sfx/count.mp3", "gain_db": -18}, ...}
A kind missing from the map is skipped. "every": 2 keeps one cue in two of that kind (busy sequences).

Rules: cues closer than --min-gap are merged, keeping the strongest kind (impact > whoosh > lock > ding > click >
count > type > pop); at most --max-per-s cues in any second (the weakest are dropped first) so the sound design
stays clean under the voice. Cues with a duration (type, count) are trimmed to it.
"""
import argparse, json, os, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

RANK = {"impact": 8, "whoosh": 7, "lock": 6, "ding": 5, "click": 4, "count": 3, "type": 2, "pop": 1}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cues")
    ap.add_argument("--map", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-gap", type=float, default=0.12)
    ap.add_argument("--max-per-s", type=int, default=3)
    a = ap.parse_args()
    cues = json.load(open(a.cues, encoding="utf-8"))["cues"]
    mp = json.load(open(a.map, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(a.map))
    seen, kept = {}, []
    for c in sorted(cues, key=lambda c: c["t"]):
        k = c["kind"]
        if k not in mp:
            continue
        n = seen[k] = seen.get(k, 0) + 1
        if (n - 1) % mp[k].get("every", 1):
            continue
        if kept and c["t"] - kept[-1]["t"] < a.min_gap:
            if RANK.get(k, 0) > RANK.get(kept[-1]["kind"], 0):
                kept[-1] = c
            continue
        kept.append(c)
    # density cap
    out = []
    for c in kept:
        window = [x for x in out if c["t"] - x["t"] < 1.0]
        if len(window) >= a.max_per_s:
            weakest = min(window, key=lambda x: RANK.get(x["kind"], 0))
            if RANK.get(c["kind"], 0) > RANK.get(weakest["kind"], 0):
                out.remove(weakest)
            else:
                continue
        out.append(c)
    sfx = []
    for c in out:
        m = mp[c["kind"]]
        f = m["file"] if os.path.isabs(m["file"]) else os.path.join(base, m["file"])
        if not os.path.exists(f):
            sys.exit(f"missing sfx file for {c['kind']}: {f}")
        e = {"file": f, "at_s": round(max(0.0, c["t"] + m.get("offset_s", 0.0)), 3), "gain_db": m.get("gain_db", -16),
             "kind": c["kind"], "from": c["id"]}
        if c.get("dur"):
            e["max_s"] = round(c["dur"] + 0.08, 3)
            e["fade_out_s"] = 0.06
        sfx.append(e)
    json.dump(sfx, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    by = {}
    for e in sfx:
        by[e["kind"]] = by.get(e["kind"], 0) + 1
    print(f"{len(cues)} cues → {len(sfx)} sfx ({', '.join(f'{k} {v}' for k, v in sorted(by.items()))}) → {a.out}")


if __name__ == "__main__":
    main()
