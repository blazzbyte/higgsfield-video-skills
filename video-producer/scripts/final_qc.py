#!/usr/bin/env python3
"""Final checks on the delivered file, plus a contact sheet and a report the user can read.

  final_qc.py final.mp4 --timeline timeline.json [--captions captions.boxes.json] [--faces faces.json]
              [--motion-qc picture.qc.json]   (the web layer's own QC: captions, safe zone, overlaps)
              [--layers picture.layers.json] [--project DIR] [--lufs -14] [--out-dir qc_final/] [--md REPORT.md]

Checks: size, fps and EXACT frame count against the timeline; an audio stream; loudness and true peak measured
on the delivered AAC; black or frozen stretches (> 0.5 s) that the plan did not ask for; caption boxes inside the
safe zone and off faces (re-checked against faces.json of the FINAL picture when given); graphics inside the frame.
With --project, adds the spend ledger (planned vs spent) to the report. Exit 1 when a check fails.
"""
import argparse, json, os, re, subprocess, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("final")
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--captions")
    ap.add_argument("--faces")
    ap.add_argument("--layers")
    ap.add_argument("--motion-qc")
    ap.add_argument("--project")
    ap.add_argument("--lufs", type=float, default=-14.0)
    ap.add_argument("--out-dir", default="qc_final")
    ap.add_argument("--md")
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    tl = json.load(open(a.timeline, encoding="utf-8"))
    fails, warns, info = [], [], {}
    p = json.loads(run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,"
                        "sample_rate,channels:format=duration", "-of", "json", a.final]).stdout)
    v = [s for s in p["streams"] if s["codec_type"] == "video"]
    au = [s for s in p["streams"] if s["codec_type"] == "audio"]
    if not v:
        sys.exit("no video stream")
    v = v[0]
    n, d = map(int, v["r_frame_rate"].split("/"))
    fps = n / d
    nf = int(run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                  "stream=nb_read_frames", "-of", "csv=p=0", a.final]).stdout.strip())
    info.update(size=f"{v['width']}x{v['height']}", fps=round(fps, 3), frames=nf, duration=float(p["format"]["duration"]),
                video_codec=v["codec_name"])
    if (v["width"], v["height"]) != (tl.get("width", 1080), tl.get("height", 1920)):
        fails.append(f"size {v['width']}x{v['height']} ≠ {tl.get('width')}x{tl.get('height')}")
    if abs(fps - tl["fps"]) > 0.01:
        fails.append(f"fps {fps} ≠ {tl['fps']}")
    if nf != tl["total_frames"]:
        fails.append(f"{nf} frames ≠ timeline {tl['total_frames']}")
    if not au:
        fails.append("no audio stream")
    else:
        info["audio"] = f"{au[0]['codec_name']} {au[0].get('sample_rate')} Hz {au[0].get('channels')} ch"
        err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", a.final, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr
        summ = err[err.rfind("Summary:"):]
        I = float(re.search(r"I:\s+(-?[\d.]+) LUFS", summ).group(1))
        tp = re.search(r"Peak:\s+(-?[\d.]+) dBFS", summ)
        tp = float(tp.group(1)) if tp else -99
        info.update(lufs=I, true_peak=tp)
        if abs(I - a.lufs) > 1.0:
            fails.append(f"loudness {I} LUFS (target {a.lufs} ±1)")
        if tp > -1.0:
            fails.append(f"true peak {tp} dBTP > -1")
    err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", a.final, "-vf", "blackdetect=d=0.5:pix_th=0.08,freezedetect=n=0.003:d=0.8",
               "-an", "-f", "null", "-"]).stderr
    blacks = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)
    freezes = re.findall(r"freeze_start: ([\d.]+)", err)
    if blacks:
        warns.append(f"black stretches at {[(float(x), float(y)) for x, y in blacks]} (fine only if planned)")
    if freezes:
        warns.append(f"frozen picture from {[float(x) for x in freezes]} s (fine for a planned hold or a still)")
    if a.captions:
        cb = json.load(open(a.captions, encoding="utf-8"))
        x0, y0, x1, y1 = cb["safe"]
        out = [e["text"] for e in cb["events"] if e["kind"] == "caption" and
               (e["box"][0] < x0 or e["box"][2] > x1 or e["box"][1] < y0 or e["box"][3] > y1)]
        if out:
            fails.append(f"captions outside the safe zone: {out[:5]}")
        if a.faces:
            fz = json.load(open(a.faces, encoding="utf-8"))["frames"]
            hit = []
            for e in cb["events"]:
                if e["kind"] != "caption":
                    continue
                for f in fz:
                    if e["t0"] <= f["t"] <= e["t1"]:
                        for b in f["faces"]:
                            ov = max(0, min(e["box"][2], b[2]) - max(e["box"][0], b[0])) * max(0, min(e["box"][3], b[3]) - max(e["box"][1], b[1]))
                            if ov > 0.0005:
                                hit.append(f"{e['text']} @ {f['t']}s")
            if hit:
                fails.append(f"captions over faces: {hit[:5]}")
        info["caption_events"] = sum(e["kind"] == "caption" for e in cb["events"])
    if a.motion_qc:
        mq = json.load(open(a.motion_qc, encoding="utf-8"))
        fails += [f"motion layer: {x}" for x in mq.get("errors", [])]
        warns += [f"motion layer: {x}" for x in mq.get("warnings", [])]
        info["caption_events"] = info.get("caption_events", 0) + mq.get("caption_groups", 0)
        info["motion"] = {k: mq.get(k) for k in ("layers", "caption_groups", "cues")}
    if a.layers:
        ly = json.load(open(a.layers, encoding="utf-8"))
        for g in ly["layers"]:
            if not all(0 <= c <= 1 for c in g["box"]):
                fails.append(f"graphic {g['id']} box outside the frame")
    sheet = os.path.join(a.out_dir, "contact_final.jpg")
    step = max(1, nf // 24)
    run(["ffmpeg", "-y", "-v", "error", "-i", a.final, "-vf", f"select='not(mod(n\\,{step}))',scale=240:-2,tile=8x3:padding=6:color=0x16121c",
         "-frames:v", "1", "-vsync", "0", sheet])
    ledger = None
    if a.project:
        here = os.path.dirname(os.path.abspath(__file__))
        r = run([sys.executable, os.path.join(here, "ledger.py"), "--project", a.project, "report", "--json"])
        ledger = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip().startswith("{") else None
    res = {"file": a.final, "info": info, "fails": fails, "warnings": warns, "contact_sheet": sheet, "ledger": ledger,
           "ok": not fails}
    json.dump(res, open(os.path.join(a.out_dir, "final_qc.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if a.md:
        L = [f"# Delivery report: {os.path.basename(a.final)}", "",
             f"- Picture: {info['size']} @ {info['fps']} fps, {info['frames']} frames ({info['duration']:.2f} s)",
             f"- Audio: {info.get('audio', 'none')}; {info.get('lufs', '?')} LUFS, true peak {info.get('true_peak', '?')} dBTP",
             f"- Captions: {info.get('caption_events', 0)} groups checked against the safe zone" + (" and faces" if a.faces else "")
             + (" and the graphics (web layer)" if a.motion_qc else ""),
             *([f"- Web layer: {info['motion']['layers']} layers, {info['motion']['cues']} sound cues"] if a.motion_qc else []),
             f"- Contact sheet: `{sheet}`", "", "## Shots", "", "| shot | frames | words |", "|---|---|---|"]
        L += [f"| {s['id']} | {s['f0']}–{s['f1']} ({s['frames']}) | {s['words']} |" for s in tl["shots"]]
        if ledger:
            L += ["", "## Spend", "", f"Total spent: **{ledger.get('total_spent')}** credits "
                  f"(cap {ledger.get('total_cap')}), {ledger.get('calls')} paid calls."]
        L += ["", "## Checks", ""] + [f"- ❌ {x}" for x in fails] + [f"- ⚠ {x}" for x in warns] + \
             (["- ✅ all automatic checks passed"] if not fails else [])
        open(a.md, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(json.dumps({"info": info, "fails": fails, "warnings": warns}, ensure_ascii=False, indent=1))
    print("FINAL QC:", "OK" if not fails else "FAIL")
    sys.exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
