#!/usr/bin/env python3
"""Automatic checks for one generated clip, before a person looks at it.

  clip_qc.py CLIP.mp4 [--need-seconds 3.2] [--aspect 9:16] [--style animated|live] [--out qc/] [--id SH03]

Measures (on frames sampled at the clip's own fps, 270 px wide):
  * format: size, aspect (±1 %), fps, duration ≥ the seconds the edit needs
  * black frames, frozen opening (a common i2v failure: the first second does not move)
  * internal CUTS (scene score + spikes after which the picture stays changed) and single-frame POPS (a spike after
    which the picture comes back: glitches, objects flashing in). Cuts are fine when the prompt asked for shots;
    compare their times with the plan. Pops are reported so the edit can avoid them.
  * motion profile: mean motion, share of "held" frames (≈0.5 means animated on twos: good for stop-motion and
    2D, suspicious for live action), and STYLE DRIFT between the first and the last second (colour-histogram and
    edge-density change: a drawn style sliding toward photo-real, or a lighting jump)
  * --transition START END: progress from the start keyframe to the end keyframe, frame by frame; a step
    above 25 % in one frame is a jump cut, not a morph (Kling start+end does this)
Writes OUT/ID_qc.json and OUT/ID_strip.jpg (8 frames) for the human review. Exit 1 when an automatic check fails.
Thresholds are first guesses, calibrated in references/lab-findings.md; treat "warn" as "look closely here".
"""
import argparse, json, os, re, subprocess, sys
import numpy as np
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


def probe(clip):
    p = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height,r_frame_rate:format=duration", "-of", "json", clip],
                                  capture_output=True, text=True, check=True).stdout)
    s = p["streams"][0]
    num, den = map(int, s["r_frame_rate"].split("/"))
    return s["width"], s["height"], num / den, float(p["format"]["duration"])


def frames(clip, w=270):
    W, H, fps, _ = probe(clip)
    h = int(round(H * w / W / 2)) * 2
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", clip, "-vf", f"scale={w}:{h}", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3).astype(np.float32), fps


def hist(f):
    q = (f // 32).astype(int)
    idx = q[..., 0] * 64 + q[..., 1] * 8 + q[..., 2]
    hh = np.bincount(idx.ravel(), minlength=512).astype(np.float64)
    return hh / hh.sum()


def edges(f):
    g = f.mean(axis=2)
    return float(np.mean(np.abs(np.diff(g, axis=0))) + np.mean(np.abs(np.diff(g, axis=1))))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clip")
    ap.add_argument("--need-seconds", type=float, default=0)
    ap.add_argument("--aspect", default="9:16")
    ap.add_argument("--style", choices=["animated", "live"], default="live")
    ap.add_argument("--out", default="qc")
    ap.add_argument("--id")
    ap.add_argument("--transition", nargs=2, metavar=("START", "END"),
                    help="start and end keyframes of a transformation shot: measures how gradual it is")
    a = ap.parse_args()
    cid = a.id or os.path.splitext(os.path.basename(a.clip))[0]
    os.makedirs(a.out, exist_ok=True)
    W, H, fps, dur = probe(a.clip)
    fr, _ = frames(a.clip)
    n = len(fr)
    fails, warns = [], []
    aw, ah = map(float, a.aspect.split(":"))
    if abs((W / H) / (aw / ah) - 1) > 0.01:
        fails.append(f"aspect {W}x{H} is not {a.aspect}")
    if dur + 1e-3 < a.need_seconds:
        fails.append(f"duration {dur:.2f}s < needed {a.need_seconds:.2f}s")
    # frame-to-frame motion
    d = np.array([np.mean(np.abs(fr[i + 1] - fr[i])) for i in range(n - 1)])
    lum = fr.mean(axis=(1, 2, 3))
    blacks = [round(i / fps, 2) for i in np.where(lum < 8)[0]]
    if blacks:
        fails.append(f"black frames at {blacks[:6]}")
    first = int(round(fps))
    if n > 2 * first and np.mean(d[:first]) < 0.15 * (np.median(d) + 1e-6):
        warns.append("frozen opening: the first second barely moves (trim it or regenerate)")
    # pops: a frame much more different than its neighbourhood
    # A spike between frame i and i+1 is either a CUT (the picture stays different afterwards) or a POP (a one-frame
    # glitch: frame i+2 looks like frame i again). The ffmpeg scene score alone misses cuts between similar shots
    # (same person, same beach), so spikes are classified here and merged with it.
    pops, spike_cuts = [], []
    for i in range(2, len(d) - 2):
        local = np.median(np.r_[d[max(0, i - 6):i - 1], d[i + 2:i + 7]]) + 1e-6
        if d[i] > 6 * local and d[i] > 6:
            back = float(np.mean(np.abs(fr[min(n - 1, i + 3)] - fr[i])))  # does the picture come back?
            (spike_cuts if back > 0.6 * d[i] else pops).append(round((i + 1) / fps, 2))
    sc = subprocess.run(["ffmpeg", "-v", "info", "-i", a.clip, "-vf", "select='gt(scene,0.4)',showinfo", "-an", "-f",
                         "null", "-"], capture_output=True, text=True).stderr
    cuts = [round(float(x), 2) for x in re.findall(r"pts_time:([\d.]+)", sc)]
    for t in spike_cuts:
        if all(abs(t - c) > 0.1 for c in cuts):
            cuts.append(t)
    # the scene filter also fires on the way into and out of a glitch frame: those are the pop, not cuts
    cuts = sorted(c for c in cuts if all(abs(c - p) > 2.5 / fps for p in pops))
    if cuts:
        warns.append(f"internal cuts at {cuts} (fine only if the prompt asked for cuts)")
    if pops:
        warns.append(f"single-frame pops at {pops[:8]} s (keep them out of the used range or cover with a cut)")
    # held = a repeated frame between moving ones (on twos, stutter). Slow motion from a static camera also has
    # small differences, but they are steady, so a frame only counts as held when it barely changes while the
    # frames around it do.
    hl = []
    for i in range(len(d)):
        around = np.r_[d[max(0, i - 3):i], d[i + 1:i + 4]]
        loc = float(np.median(around)) if len(around) else 0.0
        hl.append(loc >= 0.3 and d[i] < 0.25 * loc)
    held = float(np.mean(hl)) if hl else 0.0
    if a.style == "live" and held > 0.35:
        warns.append(f"{held:.0%} held frames: stepped/stuttering motion in a live-action clip")
    if a.style == "animated" and held < 0.15:
        warns.append(f"only {held:.0%} held frames: motion is fully smooth (no 'on twos' feel)")
    k = max(1, first)
    h0, h1 = hist(fr[:k].mean(axis=0)), hist(fr[-k:].mean(axis=0))
    hist_change = float(0.5 * np.abs(h0 - h1).sum())
    e0, e1 = edges(fr[0]), edges(fr[-1])
    edge_change = float(abs(e1 - e0) / (e0 + 1e-6))
    if hist_change > 0.45 or edge_change > 0.45:
        warns.append(f"style/lighting drift first→last second (colour {hist_change:.2f}, edges {edge_change:+.2f})")
    transition = None
    if a.transition:
        from PIL import Image
        hh, ww = fr.shape[1:3]
        ref = [np.asarray(Image.open(x).convert("RGB").resize((ww, hh)), np.float32) for x in a.transition]
        ds = np.array([np.mean(np.abs(f - ref[0])) for f in fr])
        de = np.array([np.mean(np.abs(f - ref[1])) for f in fr])
        prog = ds / (ds + de + 1e-6)  # 0 = looks like START, 1 = looks like END
        prog = (prog - prog[:3].mean()) / max(1e-6, prog[-3:].mean() - prog[:3].mean())
        step = np.diff(prog)
        k = int(np.argmax(step)) if len(step) else 0
        transition = {"max_step": round(float(step.max()), 3) if len(step) else 0, "at_s": round((k + 1) / fps, 2),
                      "reaches_end": bool(prog[-3:].mean() > 0.8)}
        if transition["max_step"] > 0.25:
            warns.append(f"transformation JUMPS at {transition['at_s']} s ({transition['max_step']:.0%} of the change in "
                         "one frame): cover it with a flash/cut or use a model that morphs")
    # review strip
    try:
        from PIL import Image, ImageDraw
        idx = [int(n * (i + 0.5) / 8) for i in range(8)]
        tiles = [Image.fromarray(fr[i].astype(np.uint8)) for i in idx]
        tw, th = tiles[0].size
        sheet = Image.new("RGB", (8 * (tw + 6) + 6, th + 30), (20, 20, 24))
        dr = ImageDraw.Draw(sheet)
        for j, (t, i) in enumerate(zip(tiles, idx)):
            sheet.paste(t, (6 + j * (tw + 6), 6))
            dr.text((8 + j * (tw + 6), th + 12), f"{i / fps:.2f}s", fill=(230, 230, 230))
        sheet.save(os.path.join(a.out, f"{cid}_strip.jpg"), quality=85)
    except Exception as e:  # the strip is a convenience; never fail QC because of it
        warns.append(f"strip not written: {e}")
    res = {"id": cid, "clip": a.clip, "size": f"{W}x{H}", "fps": round(fps, 3), "duration": round(dur, 3),
           "frames": n, "mean_motion": round(float(np.mean(d)) if len(d) else 0, 2), "held_frames": round(held, 2),
           "pops_s": pops, "cuts_s": cuts, "style_drift": {"colour": round(hist_change, 3), "edges": round(edge_change, 3)}, "transition": transition,
           "fails": fails, "warns": warns, "auto_ok": not fails}
    json.dump(res, open(os.path.join(a.out, f"{cid}_qc.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False))
    sys.exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
