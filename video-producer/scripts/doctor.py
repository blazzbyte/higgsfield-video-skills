#!/usr/bin/env python3
"""Check every tool the producer needs BEFORE any credit is spent. Prints what is missing and how to install it.

  doctor.py [--need qc,voice,captions] [--fix]

First it says WHICH Python runs the scripts: install the packages into that one. Use a venv of your own
(python -m venv ~/.venvs/video && activate it): installing into a system or another tool's Python can upgrade numpy
under that tool and break it. Every missing item is listed in ONE pass.

Groups:
  core      ffmpeg + ffprobe (with libass, loudnorm, ebur128), python numpy + Pillow           (always)
  qc        mediapipe (+ libEGL on Linux), onnxruntime, opencv, scipy  → face_tools.py
            faster-whisper → speech_check.py ; models download from Hugging Face / Google storage on first use
  voice     faster-whisper (voice.py split: word times of the provider's narration)
  captions  a bold sans font known to fontconfig (Inter, DejaVu Sans…) → captions.py
  motion    node + the playwright package + a Chromium it can launch → motion/motion_render.js (web layer).
            Keep playwright outside the skill folder (an update replaces the folder): npm i playwright in a tools
            folder and point NODE_PATH at its node_modules. PW_CHROMIUM=path to an installed Chrome skips the
            Chromium download.
--fix runs `pip install` for missing Python packages (system packages are only printed).
Exit 1 when something needed is missing.
"""
import argparse, importlib.util, os, shutil, subprocess, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

PY = {"core": [("numpy", "numpy"), ("PIL", "Pillow")],
      "qc": [("mediapipe", "mediapipe"), ("onnxruntime", "onnxruntime"), ("cv2", "opencv-python-headless"),
             ("scipy", "scipy"), ("faster_whisper", "faster-whisper")]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--need", default="core,qc,voice,captions,motion")
    ap.add_argument("--fix", action="store_true")
    a = ap.parse_args()
    need = set(a.need.split(",")) | {"core"}
    bad, pip_missing = [], []
    venv = sys.prefix != sys.base_prefix
    print(f"python: {sys.executable} ({sys.version.split()[0]}){'' if venv else ' — not a venv'}")
    if not venv:
        print("  tip: a venv of your own keeps these packages away from other tools: python -m venv ~/.venvs/video")
    if os.name == "nt" and not sys.flags.utf8_mode:
        bad.append("Windows: set PYTHONUTF8=1 (user environment variable, or the env block of Claude Code's settings) "
                   "so every script reads and writes UTF-8 (accents, ñ)")
    if os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN"):
        print("  note: an HF_TOKEN is set; the scripts download public models without it "
              "(HF_HUB_DISABLE_IMPLICIT_TOKEN=1), so an expired token does not break them")
    for b in ("ffmpeg", "ffprobe"):
        if not shutil.which(b):
            bad.append(f"{b} not found: install ffmpeg (apt-get install -y ffmpeg / brew install ffmpeg)")
    if shutil.which("ffmpeg"):
        flt = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
        for f in ("ass", "loudnorm", "ebur128", "zoompan", "blackdetect", "freezedetect"):
            if f" {f} " not in flt:
                bad.append(f"ffmpeg lacks the '{f}' filter (needs a full build{' with libass' if f == 'ass' else ''})")
    groups = set(need) | ({"qc"} if "voice" in need else set())  # voice.py split needs faster-whisper
    for g in sorted(groups & set(PY)):
        for mod, pkg in PY[g]:
            if pkg in pip_missing:
                continue
            if importlib.util.find_spec(mod) is None:  # presence first, so every missing package shows at once
                pip_missing.append(pkg)
                continue
            # installed: import it in a child process, so one broken package cannot hide the others
            r = subprocess.run([sys.executable, "-c", f"import {mod}"], capture_output=True, text=True,
                               env={**os.environ, "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1"})
            if r.returncode:
                msg = (r.stderr.strip().splitlines() or ["?"])[-1][:160]
                if "libEGL" in msg or "libGLES" in msg:
                    bad.append("mediapipe needs libEGL/libGLES: apt-get install -y libegl1 libgles2")
                else:
                    bad.append(f"{pkg} is installed but does not import ({msg}): reinstall it in this Python")
    if "voice" in need:
        print("voice: narration through the provider + voice.py split (no key needed)")
    if "captions" in need:
        fam = subprocess.run(["fc-match", "-f", "%{family[0]}", "sans:bold"], capture_output=True, text=True).stdout \
            if shutil.which("fc-match") else ""
        if fam:
            print(f"captions font: {fam} (Inter preferred: fc-match Inter)")
        elif os.name == "nt":
            print("captions font: no fontconfig on Windows; ffmpeg's libass uses the installed fonts (install Inter)")
        else:
            bad.append("no fontconfig / bold sans font: apt-get install -y fontconfig fonts-dejavu-core (Inter preferred)")
    if "motion" in need:
        chrome = next((p for p in (os.environ.get("PW_CHROMIUM"),
                                   r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                                   r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                                   "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                                   "/usr/bin/google-chrome", "/usr/bin/chromium") if p and os.path.exists(p)), None)
        if not shutil.which("node"):
            bad.append("node not found (motion layer): install Node 18+ (apt-get install -y nodejs / brew install node)")
        else:
            probe = ("const {chromium}=require('playwright');"
                     "chromium.launch({executablePath:process.env.PW_CHROMIUM||undefined})"
                     ".then(b=>b.close()).then(()=>console.log('ok')).catch(e=>{console.log(String(e).split('\\n')[0]);process.exit(2)})")
            r = subprocess.run(["node", "-e", probe], capture_output=True, text=True, timeout=90,
                               cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), "motion"))
            if r.returncode != 0:
                why = (r.stdout + r.stderr).strip().splitlines()
                why = why[-1][:160] if why else "unknown error"
                if "Cannot find module" in why:
                    bad.append("playwright missing (motion layer): in a tools folder outside the skill run `npm i playwright`"
                               " and set NODE_PATH to that folder's node_modules (a global -g install is not found)")
                elif chrome and not os.environ.get("PW_CHROMIUM"):
                    bad.append(f"Chromium will not launch ({why}): set PW_CHROMIUM={chrome} (your installed Chrome)")
                else:
                    bad.append(f"Chromium will not launch for the motion layer ({why}): npx playwright install chromium,"
                               " or set PW_CHROMIUM to a Chrome/Chromium binary")
            else:
                print("motion layer: node + playwright + chromium OK")
    if pip_missing and a.fix:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", *pip_missing])
        pip_missing = []
    if pip_missing:
        bad.append("python packages missing: pip install " + " ".join(pip_missing))
    for b in bad:
        print("MISSING", b)
    print("DOCTOR:", "OK" if not bad else f"{len(bad)} problem(s) — fix before spending credits")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
