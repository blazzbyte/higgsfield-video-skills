#!/usr/bin/env python3
"""Build the soundtrack on the frame grid: voice pieces where the timeline put them, music ducked under the voice,
sound effects placed by shot. Writes stems and mix.wav (48 kHz stereo, exactly the video's length).

  mix.py timeline.json --out-dir audio/ [--plan plan.json] [--music music.mp3] [--sfx sfx.json]
         [--music-db -8] [--duck-db -9] [--attack 0.08] [--release 0.35] [--voice-db 0] [--native clips.json]

* Voice: each piece file is placed at timeline pieces[].file_start_s and cut after trim_end_s, with a 40 ms fade.
  Pieces are never time-stretched.
* Music: looped with crossfades if short, faded out over the last 1.5 s, and DUCKED: when the voice is active the
  music drops by --duck-db, following an envelope (attack/release), not a hard switch.
* SFX: sfx.json [{"file": "sfx/rain.mp3", "shot": "SH05", "offset_s": 0.0, "gain_db": -20, "max_s": 4,
  "fade_out_s": 0.3}] or {"at_s": 12.3, …}; plan.json sfx entries work too once they have a "file".
* --native clips.json [{"shot": "SH03", "file": "clips/SH03.mp4", "in": 0.4, "gain_db": 0}]: keeps the
  clip's own audio (native dialogue or ambience) for that shot's span, with short fades at the cuts.
Levels are relative: master.py sets the final loudness.
"""
import argparse, json, os, subprocess, sys
import numpy as np
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

SR = 48000


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def db(x):
    return 10 ** (x / 20)


def fade(sig, fin=0.01, fout=0.04):
    s = sig.copy()
    a, b = min(len(s), int(fin * SR)), min(len(s), int(fout * SR))
    if a:
        s[:a] *= np.linspace(0, 1, a)[:, None]
    if b:
        s[-b:] *= np.linspace(1, 0, b)[:, None]
    return s


def put(bus, sig, start_s):
    st = int(round(start_s * SR))
    if st < 0:
        sig, st = sig[-st:], 0
    end = min(len(bus), st + len(sig))
    if end > st:
        bus[st:end] += sig[: end - st]


def loop_to(sig, n, xf_s=0.5):
    if len(sig) >= n:
        return sig[:n].copy()
    out, pos, xf = np.zeros((n, 2), np.float32), 0, int(xf_s * SR)
    while pos < n:
        seg = sig.copy()
        if pos:
            seg[:xf] *= np.linspace(0, 1, xf)[:, None]
        seg[-xf:] *= np.linspace(1, 0, xf)[:, None]
        end = min(n, pos + len(seg))
        out[pos:end] += seg[: end - pos]
        pos += len(seg) - xf
    return out


def duck_gain(voice, duck_db, attack, release, thresh_db=-45):
    hop = 240  # 5 ms
    m = voice[:, 0] ** 2 + voice[:, 1] ** 2
    n = len(m) // hop
    env = np.sqrt(m[: n * hop].reshape(n, hop).mean(axis=1) / 2 + 1e-12)
    active = (20 * np.log10(env + 1e-9) > thresh_db).astype(np.float32)
    up, dn = 1 - np.exp(-hop / (attack * SR)), 1 - np.exp(-hop / (release * SR))
    g, y = np.zeros(n, np.float32), 0.0
    # look-ahead of one attack time so the music is already down when the first syllable lands
    look = int(attack * SR / hop)
    act = np.r_[active[look:], np.zeros(look, np.float32)]
    for i in range(n):
        y += (up if act[i] > y else dn) * (act[i] - y)
        g[i] = y
    g = np.repeat(g, hop)
    g = np.r_[g, np.full(len(voice) - len(g), g[-1] if len(g) else 0)]
    return db(duck_db * g)[:, None]


def wav(path, x):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-c:a",
                    "pcm_s24le", path], input=np.clip(x, -1, 1).astype(np.float32).tobytes(), check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("timeline")
    ap.add_argument("--out-dir", default="audio")
    ap.add_argument("--plan")
    ap.add_argument("--music")
    ap.add_argument("--sfx")
    ap.add_argument("--native")
    ap.add_argument("--music-db", type=float)
    ap.add_argument("--duck-db", type=float)
    ap.add_argument("--attack", type=float, default=0.08)
    ap.add_argument("--release", type=float, default=0.35)
    ap.add_argument("--voice-db", type=float, default=0.0)
    a = ap.parse_args()
    tl = json.load(open(a.timeline, encoding="utf-8"))
    root = os.path.dirname(os.path.abspath(a.timeline))
    plan = json.load(open(a.plan, encoding="utf-8")) if a.plan else {}
    mus_cfg = plan.get("music", {})
    music_db = a.music_db if a.music_db is not None else mus_cfg.get("level_db", -8)
    duck = a.duck_db if a.duck_db is not None else mus_cfg.get("duck_db", -9)
    fps = tl["fps"]
    N = int(round(tl["total_frames"] / fps * SR))
    os.makedirs(a.out_dir, exist_ok=True)
    rel = lambda p: p if os.path.isabs(p) else os.path.join(root, p)
    cut_s = {s["id"]: s["f0"] / fps for s in tl["shots"]}
    end_s = {s["id"]: s["f1"] / fps for s in tl["shots"]}
    # voice
    voice = np.zeros((N, 2), np.float32)
    for p in tl["pieces"]:
        if not p.get("file"):
            continue
        sig = load(rel(p["file"]))[: int(p["trim_end_s"] * SR)]
        put(voice, fade(sig, 0.005, 0.04) * db(a.voice_db), p["file_start_s"])
    # native clip audio (dialogue / ambience kept from the generated clip)
    if a.native:
        for c in json.load(open(a.native, encoding="utf-8")):
            sig = load(rel(c["file"]))[int(float(c.get("in", 0)) * SR):]
            span = end_s[c["shot"]] - cut_s[c["shot"]]
            put(voice, fade(sig[: int(span * SR)], 0.02, 0.06) * db(c.get("gain_db", 0)), cut_s[c["shot"]])
    # music
    music = np.zeros((N, 2), np.float32)
    if a.music:
        m = loop_to(load(a.music), N) * db(music_db)
        tail = min(N, int(1.5 * SR))
        m[-tail:] *= np.linspace(1, 0, tail)[:, None]
        music = m * duck_gain(voice, duck, a.attack, a.release) if voice.any() else m
    # sfx
    fx = np.zeros((N, 2), np.float32)
    sfx = json.load(open(a.sfx, encoding="utf-8")) if a.sfx else [x for x in plan.get("sfx", []) if x.get("file")]
    for e in sfx:
        sig = load(rel(e["file"]))
        if e.get("max_s"):
            sig = sig[: int(e["max_s"] * SR)]
        t = e["at_s"] if "at_s" in e else cut_s[e["shot"]] + e.get("offset_s", 0.0)
        put(fx, fade(sig, 0.005, e.get("fade_out_s", 0.05)) * db(e.get("gain_db", -12)), t)
    for name, bus in (("voice", voice), ("music", music), ("sfx", fx)):
        wav(os.path.join(a.out_dir, f"{name}.wav"), bus)
    mix = voice + music + fx
    peak = float(np.abs(mix).max()) if len(mix) else 0
    if peak > 0.99:
        mix *= 0.99 / peak
    wav(os.path.join(a.out_dir, "mix.wav"), mix)
    print(f"stems + mix.wav → {a.out_dir} ({N / SR:.3f}s, peak before limit {20 * np.log10(peak + 1e-9):.1f} dBFS)")


if __name__ == "__main__":
    main()
