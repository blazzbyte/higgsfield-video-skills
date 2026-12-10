#!/usr/bin/env python3
"""Download finished generations, verify them, and close their ledger entries.

Usage:
  fetch.py [--project DIR] [--cost X] [--status generated] ID:JOB:URL:DEST [ID:JOB:URL:DEST ...]
    ID    ledger id returned by `ledger.py check` (use 0 to skip the ledger)
    JOB   provider job id
    URL   result URL
    DEST  path relative to the project (extension decides image/video/audio probing)

`--cost` is the real charge per item (from the quote, or from provider transactions).
Each file is probed (size, fps, duration, audio) and the result is printed as one JSON line per item.
"""
import argparse, json, os, subprocess, sys, time, urllib.request
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
IMG = (".png", ".jpg", ".jpeg", ".webp")
AUD = (".mp3", ".wav", ".m4a", ".flac", ".ogg")


def probe(path):
    if path.lower().endswith(IMG):
        from PIL import Image
        with Image.open(path) as im:
            return {"kind": "image", "w": im.size[0], "h": im.size[1]}
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "stream=codec_type,width,height,r_frame_rate,sample_rate:format=duration",
                        "-of", "json", path], capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    out = {"kind": "audio" if path.lower().endswith(AUD) else "video",
           "duration": round(float(d["format"].get("duration", 0)), 3), "audio": False}
    for s in d.get("streams", []):
        if s["codec_type"] == "video":
            num, den = map(int, s["r_frame_rate"].split("/"))
            out.update(w=s["width"], h=s["height"], fps=round(num / den, 3))
        elif s["codec_type"] == "audio":
            out["audio"] = True
            out["sample_rate"] = int(s.get("sample_rate", 0))
    return out


def download(url, dest, tries=4):
    for k in range(tries):
        try:
            tmp = dest + ".part"
            urllib.request.urlretrieve(url, tmp)
            os.replace(tmp, dest)
            return
        except Exception as e:  # network hiccup: back off and retry
            if k == tries - 1:
                raise
            print(f"retry {k + 1} after error: {e}", file=sys.stderr)
            time.sleep(2 ** k)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=os.environ.get("VP_PROJECT", "."))
    ap.add_argument("--cost", type=float)
    ap.add_argument("--status", default="generated")
    ap.add_argument("items", nargs="+")
    a = ap.parse_args()
    bad = 0
    for spec in a.items:
        lid, job, rest = spec.split(":", 2)
        url, dest = rest.rsplit(":", 1)
        out = os.path.join(a.project, dest)
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        try:
            download(url, out)
            info = probe(out)
        except Exception as e:
            bad += 1
            print(json.dumps({"id": lid, "dest": dest, "error": str(e)}))
            continue
        if lid != "0":
            cmd = [sys.executable, "-I", os.path.join(HERE, "ledger.py"), "--project", a.project, "record",
                   "--id", lid, "--status", a.status, "--job", job, "--asset", dest]
            if a.cost is not None:
                cmd += ["--cost", str(a.cost)]
            subprocess.run(cmd, check=True, capture_output=True)
        print(json.dumps({"id": lid, "dest": dest, **info}))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
