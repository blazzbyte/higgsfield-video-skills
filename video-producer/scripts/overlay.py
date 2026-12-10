#!/usr/bin/env python3
"""Burn the code-made layers onto the assembled picture: captions (ASS) and graphics (logo, product, CTA, map…).

  overlay.py base.mp4 OUT.mp4 [--ass captions.ass] [--plan plan.json] [--graphics graphics.json] [--crf 14]

Graphics come from plan.json → graphics (or a separate JSON list), paths relative to that file:
  {"id": "logo", "type": "image", "path": "assets/logo.png", "from_s": 25.0, "to_s": 30.0,
   "box": [0.25, 0.42, 0.75, 0.52], "fade_s": 0.2}
     box = normalised [x0, y0, x1, y1]; the image is scaled to fit inside it, keeping its aspect, and centred.
  {"id": "intro", "type": "video", "path": "gfx/counter.mov", "from_s": 3.0, "box": [0, 0, 1, 1]}
     a pre-rendered clip WITH alpha (ProRes 4444 / PNG MOV / WebM VP9) rendered in code (HTML, Remotion, manim…).
Text, numbers, logos and prices always come in through here — never from the video model.
The output has no audio (master.py adds it). Writes OUT.layers.json with every graphic's box for final_qc.
"""
import argparse, json, os, subprocess, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


def probe(path):
    p = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height,r_frame_rate", "-of", "json", path],
                                  capture_output=True, text=True, check=True).stdout)["streams"][0]
    n, d = map(int, p["r_frame_rate"].split("/"))
    return p["width"], p["height"], n / d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base")
    ap.add_argument("out")
    ap.add_argument("--ass")
    ap.add_argument("--plan")
    ap.add_argument("--graphics")
    ap.add_argument("--crf", type=int, default=14)
    a = ap.parse_args()
    W, H, fps = probe(a.base)
    gfx, root = [], "."
    if a.graphics:
        gfx, root = json.load(open(a.graphics, encoding="utf-8")), os.path.dirname(os.path.abspath(a.graphics))
    elif a.plan:
        gfx, root = json.load(open(a.plan, encoding="utf-8")).get("graphics", []), os.path.dirname(os.path.abspath(a.plan))
    inputs, chains, last = ["-i", a.base], [], "0:v"
    layers = []
    for k, g in enumerate(gfx, start=1):
        path = os.path.join(root, g["path"])
        if not os.path.exists(path):
            sys.exit(f"graphic {g.get('id')}: {path} not found")
        x0, y0, x1, y1 = g.get("box", [0, 0, 1, 1])
        bw, bh = int((x1 - x0) * W), int((y1 - y0) * H)
        t0, t1 = float(g.get("from_s", 0)), g.get("to_s")
        fade = float(g.get("fade_s", 0.2))
        if g.get("type", "image") == "image":
            inputs += ["-loop", "1", "-framerate", f"{fps:g}", "-i", path]
        else:
            inputs += ["-itsoffset", f"{t0:.3f}", "-i", path]
        f = [f"[{k}:v]format=rgba", f"scale={bw}:{bh}:force_original_aspect_ratio=decrease:flags=lanczos"]
        if fade > 0:
            f.append(f"fade=t=in:st={t0:.3f}:d={fade:.3f}:alpha=1")
            if t1 is not None:
                f.append(f"fade=t=out:st={float(t1) - fade:.3f}:d={fade:.3f}:alpha=1")
        chains.append(",".join(f) + f"[g{k}]")
        en = f"between(t,{t0:.3f},{float(t1):.3f})" if t1 is not None else f"gte(t,{t0:.3f})"
        x = f"{int(x0 * W)}+({bw}-overlay_w)/2"
        y = f"{int(y0 * H)}+({bh}-overlay_h)/2"
        chains.append(f"[{last}][g{k}]overlay=x='{x}':y='{y}':enable='{en}':eof_action=pass:shortest=0[v{k}]")
        last = f"v{k}"
        layers.append({"id": g.get("id", f"g{k}"), "t0": t0, "t1": t1, "box": [x0, y0, x1, y1]})
    if a.ass:
        ass = os.path.abspath(a.ass).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        chains.append(f"[{last}]ass='{ass}'[vout]")
        last = "vout"
    if not chains:
        sys.exit("nothing to overlay (give --ass and/or graphics)")
    fc = ";".join(chains)
    cmd = ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", fc, "-map", f"[{last}]", "-frames:v",
           subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                           "stream=nb_read_frames", "-of", "csv=p=0", a.base], capture_output=True, text=True).stdout.strip(),
           "-c:v", "libx264", "-crf", str(a.crf), "-preset", "medium", "-pix_fmt", "yuv420p", "-r", f"{fps:g}", "-an", a.out]
    subprocess.run(cmd, check=True)
    json.dump({"width": W, "height": H, "layers": layers, "ass": a.ass},
              open(os.path.splitext(a.out)[0] + ".layers.json", "w", encoding="utf-8"), indent=1)
    print(f"→ {a.out} ({len(layers)} graphics" + (", captions" if a.ass else "") + ")")


if __name__ == "__main__":
    main()
