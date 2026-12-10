#!/usr/bin/env python3
"""Cut the picture to the frame: one segment per shot of timeline.json, taken from the clip in edl.json.

  assemble.py timeline.json edl.json OUT.mp4 [--crf 12] [--keep-parts]

edl.json (paths relative to edl.json):
  {"SH01": {"clip": "clips/SH01.mp4", "in": 0.4},                    # take from 0.4 s, real speed
   "SH02": {"clip": "clips/SH02.mp4", "in": 0.2, "out": 3.1},         # fit [in,out] into the shot (speed change)
   "SH03": {"clip": "clips/SH03.mp4", "in": 0.0, "on_twos": true},    # hold every 2nd frame (2D / stop-motion feel)
   "SH04": {"image": "frames/map.png", "kenburns": [1.0, 1.08]},      # still (code graphic, photo) with a slow zoom
   "SH05": {"clip": "clips/SH05.mp4", "in": 1.0, "fit": "pad"},       # letterbox instead of crop
   "SH06": {"color": "#0B0C10"}}                                       # plain plate under a motion-graphics shot
Every segment is normalised to the timeline size and fps (frames duplicated, never interpolated), SAR 1,
yuv420p, and cut to EXACTLY the shot's frame count. A clip that runs out early is held on its last frame and
reported (better: regenerate it longer). Audio is not used here: the mix is built separately.
"""
import argparse, json, os, subprocess, sys, tempfile
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


def probe_dur(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    return float(out) if out else 0.0


def count_frames(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                          "stream=nb_read_frames", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return int(out.strip() or 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("timeline")
    ap.add_argument("edl")
    ap.add_argument("out")
    ap.add_argument("--crf", type=int, default=12)
    ap.add_argument("--keep-parts", action="store_true")
    a = ap.parse_args()
    tl = json.load(open(a.timeline, encoding="utf-8"))
    edl = json.load(open(a.edl, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(a.edl))
    FPS, W, H = tl["fps"], tl.get("width", 1080), tl.get("height", 1920)
    tmp = tempfile.mkdtemp(prefix="asm_", dir=os.path.dirname(os.path.abspath(a.out)) or ".")
    parts, notes = [], []
    for s in tl["shots"]:
        sid, n = s["id"], s["frames"]
        if sid not in edl:
            sys.exit(f"{sid}: missing from edl.json")
        e = edl[sid]
        fit = e.get("fit", "crop")
        if fit == "pad":
            geo = [f"scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos",
                   f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black"]
        else:
            geo = [f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos", f"crop={W}:{H}"]
        need_s = n / FPS
        part = os.path.join(tmp, f"{sid}.mp4")
        if "color" in e:  # the motion layer draws this shot's background; a flat plate keeps the grid exact
            c = e["color"].lstrip("#")
            cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c=0x{c}:s={W}x{H}:r={FPS}",
                   "-vf", "setsar=1,format=yuv420p", "-frames:v", str(n)]
        elif "image" in e:
            src = os.path.join(base, e["image"])
            z0, z1 = e.get("kenburns", [1.0, 1.0])
            # zoompan works on a large canvas to avoid jitter, then the result is scaled to the output
            vf = [f"scale={2 * W}:{2 * H}:force_original_aspect_ratio=increase,crop={2 * W}:{2 * H}",
                  f"zoompan=z='{z0}+({z1}-{z0})*on/{max(1, n - 1)}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                  f":d={n}:s={W}x{H}:fps={FPS}", "setsar=1", "format=yuv420p"]
            cmd = ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", src, "-vf", ",".join(vf), "-frames:v", str(n)]
        else:
            src = os.path.join(base, e["clip"])
            t_in = float(e.get("in", 0.0))
            avail = probe_dur(src) - t_in
            vf = []
            if e.get("out") is not None:
                span = float(e["out"]) - t_in
                vf.append(f"setpts={need_s / span:.6f}*(PTS-STARTPTS)")
                if not 0.5 <= need_s / span <= 2.0:
                    notes.append(f"{sid}: speed factor {span / need_s:.2f}x (outside 0.5-2x looks wrong)")
                src_args = ["-ss", f"{t_in:.3f}", "-t", f"{span + 0.2:.3f}"]
            else:
                vf.append("setpts=PTS-STARTPTS")
                src_args = ["-ss", f"{t_in:.3f}", "-t", f"{need_s + 0.3:.3f}"]
                if avail + 1e-3 < need_s:
                    notes.append(f"{sid}: clip has {avail:.2f}s after in={t_in}, shot needs {need_s:.2f}s: "
                                 "last frame held (regenerate longer or move `in`)")
            if e.get("on_twos"):
                vf += [f"fps={FPS / 2}", f"fps={FPS}"]
            else:
                vf.append(f"fps={FPS}")
            vf += geo + ["setsar=1", f"tpad=stop={n}:stop_mode=clone", f"trim=end_frame={n}", "format=yuv420p"]
            cmd = ["ffmpeg", "-y", "-v", "error", *src_args, "-i", src, "-vf", ",".join(vf), "-an"]
        cmd += ["-c:v", "libx264", "-crf", str(a.crf), "-preset", "medium", "-r", str(FPS), part]
        subprocess.run(cmd, check=True)
        got = count_frames(part)
        if got != n:
            sys.exit(f"{sid}: {got} frames, expected {n}")
        parts.append(part)
        print(f"{sid}: {n} frames OK")
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w", encoding="utf-8").write("".join(f"file '{p}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", a.out], check=True)
    total = count_frames(a.out)
    for x in notes:
        print("NOTE", x)
    if total != tl["total_frames"]:
        sys.exit(f"assembled {total} frames, timeline says {tl['total_frames']}")
    if not a.keep_parts:
        for p in parts:
            os.remove(p)
        os.remove(lst)
        os.rmdir(tmp)
    print(f"→ {a.out}: {total} frames, {W}x{H} @ {FPS} fps")


if __name__ == "__main__":
    main()
