#!/usr/bin/env python3
"""Synthetic project for the regression test: no credits, no network. Usage: make_fixture.py DIR"""
import json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

D = sys.argv[1]
os.makedirs(f"{D}/voice", exist_ok=True)
os.makedirs(f"{D}/clips", exist_ok=True)
os.makedirs(f"{D}/assets", exist_ok=True)
SR = 48000


def wav(path, x, sr=SR):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-", path],
                   input=x.astype(np.float32).tobytes(), check=True)


pieces = {"A": "Ethan llevaba tres noches sin dormir.",
          "B": "Nadie en la clínica le creía que algo andaba mal.",
          "C": "Hasta que una doctora decidió repetir el análisis."}
rng = np.random.default_rng(1)
words_json = []
for pid, text in pieces.items():
    ws, t, sig = [], 0.06, [np.zeros(int(0.06 * SR))]
    for w in text.split():
        d = 0.09 + 0.045 * len(w.strip(".,"))
        tt = np.arange(int(d * SR)) / SR
        burst = 0.3 * np.sin(2 * np.pi * 180 * tt) * np.sin(np.pi * tt / d) * (1 + 0.3 * rng.normal(size=len(tt)))
        sig += [burst, np.zeros(int(0.07 * SR))]
        ws.append({"w": w, "start": round(t, 3), "end": round(t + d, 3)})
        t += d + 0.07
    sig.append(np.zeros(int(0.2 * SR)))
    wav(f"{D}/voice/{pid}.wav", np.concatenate(sig))
    words_json.append({"id": pid, "file": f"voice/{pid}.wav", "words": ws})
json.dump(words_json, open(f"{D}/voice/words.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# clips: test patterns at 24 fps, 720x1280 (the edit normalises to 540x960 @ 30)
for i, (cid, sec) in enumerate([("SH01", 4), ("SH02", 4), ("SH03", 4), ("SH04", 3)]):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=size=720x1280:rate=24:duration={sec}",
                    "-vf", f"hue=h={i * 70}", "-pix_fmt", "yuv420p", f"{D}/clips/{cid}.mp4"], check=True)
# a clip with one glitch frame (pop) and one hard cut, for clip_qc
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=24:duration=2",
                "-f", "lavfi", "-i", "smptebars=size=360x640:rate=24:duration=2", "-filter_complex",
                "[0:v]split[a][b];[a]trim=end_frame=24,setpts=PTS-STARTPTS[a1];"
                "[b]trim=start_frame=24,setpts=PTS-STARTPTS[b1];"
                "color=c=white:size=360x640:rate=24:duration=0.0417[w];"
                "[a1][w][b1][1:v]concat=n=4:v=1:a=0,format=yuv420p", f"{D}/clips/glitch.mp4"], check=True)
# logo
img = Image.new("RGBA", (600, 200), (0, 0, 0, 0))
dr = ImageDraw.Draw(img)
dr.rounded_rectangle((0, 0, 599, 199), 40, fill=(20, 160, 90, 255))
dr.ellipse((40, 50, 140, 150), fill=(255, 255, 255, 255))
img.save(f"{D}/assets/logo.png")
# music (8 s chord: looped by mix.py) and one sfx
t = np.arange(8 * SR) / SR
wav(f"{D}/assets/music.wav", 0.2 * sum(np.sin(2 * np.pi * f * t) for f in (220, 277.2, 329.6)) / 3)
wav(f"{D}/assets/sfx.wav", 0.5 * rng.normal(size=int(0.4 * SR)) * np.linspace(1, 0, int(0.4 * SR)))

plan = {"version": 1, "title": "fixture",
        "brief": {"aspect": "9:16", "width": 540, "height": 960, "fps": 30, "duration_s": 14, "duration_mode": "max",
                  "language": "es"},
        "voice": {"mode": "tts", "pieces": [{"id": "A", "text": pieces["A"], "target_s": 0.4},
                                            {"id": "B", "text": pieces["B"], "target_s": 3.6},
                                            {"id": "C", "text": pieces["C"], "target_s": 7.6}]},
        "characters": [], "locations": [],
        "shots": [{"id": "SH01", "piece": "A", "starts_at": {"piece": "A", "at": "start"}, "demonstrates": "x",
                   "technique": "i2v", "seconds": 4},
                  {"id": "SH02", "piece": "B", "starts_at": {"piece": "B", "word": "Nadie"}, "demonstrates": "x",
                   "technique": "i2v", "seconds": 4},
                  {"id": "SH03", "piece": "C", "starts_at": {"piece": "C", "word": "Hasta"}, "demonstrates": "x",
                   "technique": "i2v", "seconds": 4, "label": "Recreación con IA"},
                  {"id": "SH04", "piece": "C", "starts_at": {"piece": "C", "word": "repetir"}, "demonstrates": "x",
                   "technique": "still_motion", "seconds": 3}],
        "graphics": [{"id": "logo", "type": "image", "path": "assets/logo.png", "from_s": 9.5, "to_s": 11.5,
                      "box": [0.25, 0.40, 0.75, 0.50]}],
        "captions": {"mode": "karaoke", "keywords": ["dormir", "repetir"], "max_chars": 22},
        "music": {"level_db": -10, "duck_db": -9},
        "sfx": [{"shot": "SH02", "offset_s": 0.1, "file": "assets/sfx.wav", "gain_db": -12}]}
json.dump(plan, open(f"{D}/plan.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump({"SH01": {"clip": "clips/SH01.mp4", "in": 0.2}, "SH02": {"clip": "clips/SH02.mp4", "in": 0.1, "on_twos": True},
           "SH03": {"clip": "clips/SH03.mp4", "in": 0.0, "out": 2.5},
           "SH04": {"image": "assets/still.png", "kenburns": [1.0, 1.1]}}, open(f"{D}/edl.json", "w", encoding="utf-8"), indent=1)
Image.new("RGB", (1080, 1920), (40, 60, 120)).save(f"{D}/assets/still.png")
print("fixture →", D)
