#!/usr/bin/env python3
"""A clean sound-effects kit for explainers, synthesised locally with ffmpeg: 0 credits, no key, no download.

  sfx_kit.py OUTDIR            writes OUTDIR/{whoosh,pop,impact,type,count,ding,lock,click}.wav + OUTDIR/sfx_map.json

The map is what cues_to_sfx.py reads, so the motion layer's cues (scene change → whoosh, stamp → impact,
counter → ticks…) get a sound without any generation. Short, dry and quiet under a voice; replace any file with
your own and keep the name. Generated SFX from the provider are for ambiences (rain, a street) only.
"""
import json, os, subprocess, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

# name: (ffmpeg aevalsrc expression, duration s, extra filter, gain in the map dB)
KIT = {
    "whoosh": ("(random(0)*2-1)*sin(PI*t/0.45)", 0.45, "highpass=f=350,lowpass=f=3800,volume=0.8", -15),
    "pop": ("sin(2*PI*(950-5200*t)*t)*exp(-38*t)", 0.12, "volume=0.9", -18),
    "impact": ("sin(2*PI*(105-160*t)*t)*exp(-7*t)+0.35*(random(0)*2-1)*exp(-35*t)", 0.6, "lowpass=f=2600,volume=1.0", -9),
    "type": ("(random(0)*2-1)*exp(-140*mod(t,0.085))", 1.0, "highpass=f=1800,volume=0.45", -20),
    "count": ("sin(2*PI*2100*t)*exp(-70*mod(t,0.07))", 1.0, "volume=0.35", -22),
    "ding": ("(sin(2*PI*1318*t)+0.45*sin(2*PI*2637*t))*exp(-4.5*t)", 0.9, "volume=0.5", -16),
    "lock": ("(random(0)*2-1)*(exp(-160*t)+gte(t,0.07)*exp(-160*(t-0.07)))", 0.18, "lowpass=f=5200,volume=0.9", -14),
    "click": ("sin(2*PI*1500*t)*exp(-90*t)+0.3*(random(0)*2-1)*exp(-220*t)", 0.07, "volume=0.8", -16),
}


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    m = {}
    for name, (expr, dur, flt, gain) in KIT.items():
        path = os.path.join(out, f"{name}.wav")
        src = f"aevalsrc=exprs='{expr}':s=44100:d={dur}"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", src, "-af",
                        f"{flt},afade=t=out:st={max(0, dur - 0.03):.3f}:d=0.03", "-ac", "2", path], check=True)
        m[name] = {"file": f"{name}.wav", "gain_db": gain}
    json.dump(m, open(os.path.join(out, "sfx_map.json"), "w", encoding="utf-8"), indent=1)
    print(f"{len(m)} sounds → {os.path.join(out, 'sfx_map.json')}")


if __name__ == "__main__":
    main()
