#!/usr/bin/env python3
"""Review sheets: put images (or frames sampled from videos) side by side with labels.

Usage:
  contact_sheet.py OUT.jpg FILE[=label] [FILE[=label] ...] [--height 640] [--cols 6] [--frames 1]
    --frames N   for videos, sample N evenly spaced frames per file (default 1 = middle frame)
    --at T       for videos, take the frame at T seconds instead (overrides --frames)

Use it before every approval gate: a person (or the agent) judges many candidates in one look.
"""
import sys, argparse, io, os, subprocess
from PIL import Image, ImageDraw
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

VID = (".mp4", ".mov", ".webm", ".mkv")


def video_frames(path, n, at, height):
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True, check=True).stdout.strip() or 0)
    times = [at] if at is not None else [d * (i + 0.5) / n for i in range(n)]
    out = []
    for t in times:
        png = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", path, "-frames:v", "1",
                              "-vf", f"scale=-2:{height}", "-f", "image2pipe", "-vcodec", "png", "-"],
                             capture_output=True).stdout
        if png:
            out.append((Image.open(io.BytesIO(png)).convert("RGB"), f"{t:.1f}s"))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--height", type=int, default=640)
    ap.add_argument("--cols", type=int, default=6)
    ap.add_argument("--frames", type=int, default=1)
    ap.add_argument("--at", type=float)
    a = ap.parse_args()
    tiles = []
    for spec in a.files:
        path, _, label = spec.partition("=")
        label = label or os.path.basename(path)
        if path.lower().endswith(VID):
            for im, t in video_frames(path, a.frames, a.at, a.height):
                tiles.append((im, f"{label} @{t}"))
        else:
            im = Image.open(path).convert("RGB")
            im = im.resize((max(1, int(im.width * a.height / im.height)), a.height))
            tiles.append((im, label))
    if not tiles:
        raise SystemExit("nothing to draw")
    cols = min(a.cols, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    cw = max(t[0].width for t in tiles)
    pad, lab = 8, 28
    sheet = Image.new("RGB", (cols * (cw + pad) + pad, rows * (a.height + lab + pad) + pad), (20, 20, 24))
    d = ImageDraw.Draw(sheet)
    for k, (im, label) in enumerate(tiles):
        r, c = divmod(k, cols)
        x, y = pad + c * (cw + pad), pad + r * (a.height + lab + pad)
        sheet.paste(im, (x, y))
        d.text((x + 4, y + a.height + 6), label[:60], fill=(235, 235, 235))
    sheet.save(a.out, quality=86)
    print(a.out, f"{len(tiles)} tiles")


if __name__ == "__main__":
    main()
