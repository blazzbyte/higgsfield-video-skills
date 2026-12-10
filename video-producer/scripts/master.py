#!/usr/bin/env python3
"""Final loudness and mux: two-pass loudnorm on the mix, AAC, and the loudness MEASURED ON THE DELIVERED FILE.

  master.py picture.mp4 mix.wav OUT.mp4 [--lufs -14] [--tp -1.5] [--lra 11] [--tol 0.5] [--aac 256k]

Social platforms normalise to about -14 LUFS; peaks must stay under -1 dBTP after AAC encoding (the encoder adds
overshoot, so the target is -1.5 and the result is checked on the encoded file). If the encoded file misses the
target by more than --tol LU, a gain correction is applied and it is encoded again (2 tries).
The picture stream is copied, not re-encoded. Writes OUT.loudness.json.
"""
import argparse, json, re, subprocess, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


def loudnorm_measure(path, I, TP, LRA):
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af",
                          f"loudnorm=I={I}:TP={TP}:LRA={LRA}:print_format=json", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    return json.loads(err[err.rindex("{"):err.rindex("}") + 1])


def ebur128(path):
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vn", "-af", "ebur128=peak=true",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    summ = err[err.rfind("Summary:"):]
    I = float(re.search(r"I:\s+(-?[\d.]+) LUFS", summ).group(1))
    tp = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summ)
    return I, float(tp.group(1)) if tp and tp.group(1) != "-inf" else -99.0


def frames(path):
    return int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                               "stream=nb_read_frames", "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("picture")
    ap.add_argument("mix")
    ap.add_argument("out")
    ap.add_argument("--lufs", type=float, default=-14.0)
    ap.add_argument("--tp", type=float, default=-1.5)
    ap.add_argument("--lra", type=float, default=11.0)
    ap.add_argument("--tol", type=float, default=0.5)
    ap.add_argument("--aac", default="256k")
    a = ap.parse_args()
    m = loudnorm_measure(a.mix, a.lufs, a.tp, a.lra)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", a.picture],
                               capture_output=True, text=True).stdout.strip())
    gain, tries = 0.0, []
    for k in range(3):
        af = (f"loudnorm=I={a.lufs}:TP={a.tp}:LRA={a.lra}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
              f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:"
              f"linear=true,volume={gain:.2f}dB,aresample=48000,apad,atrim=end={dur:.6f}")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", a.picture, "-i", a.mix, "-map", "0:v:0", "-map", "1:a:0",
                        "-c:v", "copy", "-af", af, "-c:a", "aac", "-b:a", a.aac, "-ar", "48000", "-ac", "2",
                        "-movflags", "+faststart", "-shortest", a.out], check=True)
        I, tp = ebur128(a.out)
        tries.append({"gain_db": round(gain, 2), "lufs": I, "true_peak": tp})
        if abs(I - a.lufs) <= a.tol and tp <= -1.0:
            break
        if tp > -1.0 and abs(I - a.lufs) <= a.tol:
            gain += -1.0 - tp - 0.2
        else:
            gain += a.lufs - I
    ok = abs(tries[-1]["lufs"] - a.lufs) <= a.tol and tries[-1]["true_peak"] <= -1.0
    rep = {"target_lufs": a.lufs, "target_tp": a.tp, "measured_on": a.out, "tries": tries, "ok": ok,
           "video_frames": frames(a.out), "source_mix": {"lufs": float(m["input_i"]), "tp": float(m["input_tp"])}}
    json.dump(rep, open(re.sub(r"\.mp4$", "", a.out) + ".loudness.json", "w", encoding="utf-8"), indent=1)
    print(f"→ {a.out}: {tries[-1]['lufs']:.2f} LUFS, true peak {tries[-1]['true_peak']:.2f} dBTP "
          f"({len(tries)} pass{'es' if len(tries) > 1 else ''}) {'OK' if ok else 'OUT OF SPEC'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
