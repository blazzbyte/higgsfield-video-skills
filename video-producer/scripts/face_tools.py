#!/usr/bin/env python3
"""Face checks that catch the two classic failures of realistic AI video: identity drift and bad lip sync.

  identity REF.png FILE [FILE ...] [--fps 2] [--min 0.50] [--lookalike 0.42]
      Cosine similarity of face embeddings (AuraFace, Apache-2.0) between a reference face and each image,
      or frames of each video. Prints per-file min/median and a verdict: ok / LOOKALIKE / DRIFT / no_face.
      Lab calibration: same person carried by a reference 0.57-0.85 in stills, 0.53-0.68 in video frames (angles, motion blur, lipsync re-renders); two text-only renders of the SAME written
      description 0.46 (a look-alike, not the same person); unrelated or Soul-2-with-image-ref 0.19-0.31.
  lipsync VIDEO [--audio VOICE.wav] [--fps 25]
      Correlates mouth opening (MediaPipe landmarks) with the speech envelope. Reports best correlation, its lag
      (ms, + = video late), mouth motion during silence and frozen mouth during speech.
  boxes FILE [--fps 5] [--out faces.json]
      Face boxes per sampled frame (normalised 0-1) so captions and graphics can stay off faces.

Models are downloaded once to ~/.cache/video-producer/models (MediaPipe face landmarker from Google storage,
AuraFace glintr100.onnx from Hugging Face). Needs: pip install mediapipe onnxruntime opencv-python-headless.
Thresholds are calibrated in the planning skill's references/lab-findings.md.
"""
import argparse, json, os, subprocess, sys, urllib.request
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
os.environ.setdefault("GLOG_minloglevel", "3")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
import numpy as np

CACHE = os.path.expanduser("~/.cache/video-producer/models")
MODELS = {
    "face_landmarker.task": "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
    "glintr100.onnx": "https://huggingface.co/fal/AuraFace-v1/resolve/main/glintr100.onnx",
}
ARC = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]],
               np.float32)
VID = (".mp4", ".mov", ".webm", ".mkv")


def model(name):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, name)
    if not os.path.exists(p):
        print(f"downloading {name} ...", file=sys.stderr)
        urllib.request.urlretrieve(MODELS[name], p + ".part")
        os.replace(p + ".part", p)
    return p


_lm = None


def landmarker():
    global _lm
    if _lm is None:
        from mediapipe.tasks.python import vision, BaseOptions
        opts = vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=model("face_landmarker.task")),
                                            num_faces=4, running_mode=vision.RunningMode.IMAGE)
        _lm = vision.FaceLandmarker.create_from_options(opts)
    return _lm


def faces(rgb):
    """List of (N,2) pixel landmark arrays, largest face first."""
    import mediapipe as mp
    res = landmarker().detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
    h, w = rgb.shape[:2]
    out = [np.array([[p.x * w, p.y * h] for p in f], np.float32) for f in res.face_landmarks]
    out.sort(key=lambda a: -(np.ptp(a[:, 0]) * np.ptp(a[:, 1])))
    return out


def five_points(lm):
    eye_a, eye_b = (lm[33] + lm[133]) / 2, (lm[362] + lm[263]) / 2
    eyes = sorted([eye_a, eye_b], key=lambda p: p[0])
    mouth = sorted([lm[61], lm[291]], key=lambda p: p[0])
    return np.array([eyes[0], eyes[1], lm[1], mouth[0], mouth[1]], np.float32)


_rec = None


def embed(rgb, lm):
    import cv2
    global _rec
    if _rec is None:
        import onnxruntime as ort
        _rec = ort.InferenceSession(model("glintr100.onnx"), providers=["CPUExecutionProvider"])
    M, _ = cv2.estimateAffinePartial2D(five_points(lm), ARC, method=cv2.LMEDS)
    crop = cv2.warpAffine(rgb, M, (112, 112), borderValue=0)
    x = ((crop.astype(np.float32) - 127.5) / 127.5).transpose(2, 0, 1)[None]
    v = _rec.run(None, {_rec.get_inputs()[0].name: x})[0][0]
    return v / (np.linalg.norm(v) + 1e-9)


def read_image(path):
    from PIL import Image
    return np.array(Image.open(path).convert("RGB"))


def video_frames(path, fps, max_side=720):
    """Yield (t, rgb) sampled at fps."""
    pr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                         "-of", "csv=p=0", path], capture_output=True, text=True, check=True).stdout.strip().split(",")
    w, h = int(pr[0]), int(pr[1])
    s = min(1.0, max_side / max(w, h))
    W, H = int(w * s) // 2 * 2, int(h * s) // 2 * 2
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps={fps},scale={W}:{H}", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    k = 0
    while True:
        buf = p.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        yield k / fps, np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        k += 1
    p.wait()


def cmd_identity(a):
    ref_img = read_image(a.ref)
    f = faces(ref_img)
    if not f:
        sys.exit(f"no face in reference {a.ref}")
    ref = embed(ref_img, f[0])
    report, bad = [], 0
    for path in a.files:
        sims, missing = [], 0
        frames = video_frames(path, a.fps) if path.lower().endswith(VID) else [(0.0, read_image(path))]
        for t, rgb in frames:
            ff = faces(rgb)
            if not ff:
                missing += 1
                continue
            sims.append(max(float(ref @ embed(rgb, lm)) for lm in ff))
        row = {"file": path, "frames": len(sims) + missing, "no_face": missing,
               "min": round(min(sims), 3) if sims else None, "median": round(float(np.median(sims)), 3) if sims else None}
        if not sims:
            row["verdict"] = "no_face"
        elif row["median"] >= a.min:
            row["verdict"] = "ok"
        elif row["median"] >= a.lookalike:
            row["verdict"] = "LOOKALIKE"  # similar type, probably not the same person: a human decides
        else:
            row["verdict"] = "DRIFT"
        bad += row["verdict"] != "ok"
        report.append(row)
        print(json.dumps(row))
    sys.exit(1 if bad else 0)


def audio_env(path, fps, n):
    """Linear RMS envelope, one value per video frame (None when the file has no audio)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True).stdout
    x = np.frombuffer(raw, np.float32)
    if x.size == 0:
        return None
    hop = 16000 / fps
    return np.array([np.sqrt(np.mean(x[int(i * hop):int((i + 1) * hop)] ** 2) + 1e-12) if int(i * hop) < len(x) else 1e-6
                     for i in range(n)])  # audio can end a few frames before the picture


def bandpass(v, fps, lo=1.0, hi=8.0):
    """Keep syllable-rate movement (1-8 Hz): removes slow head motion and loudness trends."""
    from scipy.signal import butter, filtfilt
    b, a = butter(2, [lo / (fps / 2), min(hi, fps / 2 - 0.5) / (fps / 2)], btype="band")
    return filtfilt(b, a, v - v.mean())


def lag_corr(a, e, k):
    za, ze = (a - a.mean()) / (a.std() + 1e-9), (e - e.mean()) / (e.std() + 1e-9)
    x, y = (za[k:], ze[:len(ze) - k]) if k >= 0 else (za[:k], ze[-k:])
    return float(np.mean(x * y))


def cmd_lipsync(a):
    ap_ = []
    for t, rgb in video_frames(a.video, a.fps):
        ff = faces(rgb)
        if ff:
            lm = ff[0]
            ap_.append(np.linalg.norm(lm[13] - lm[14]) / (np.linalg.norm(lm[10] - lm[152]) + 1e-6))
        else:
            ap_.append(np.nan)
    ap_ = np.array(ap_)
    env = audio_env(a.audio or a.video, a.fps, len(ap_))
    if env is None:
        sys.exit("no audio track to compare with")
    valid = ~np.isnan(ap_)
    if valid.mean() < 0.5:
        print(json.dumps({"video": a.video, "verdict": "no_face", "face_frames": round(float(valid.mean()), 2)}))
        sys.exit(1)
    apf = np.where(valid, ap_, np.nanmedian(ap_))
    A, E = bandpass(apf, a.fps), bandpass(env, a.fps)
    near = {k: lag_corr(A, E, k) for k in range(-int(0.2 * a.fps), int(0.2 * a.fps) + 1)}
    lag = max(near, key=near.get)
    far = [abs(lag_corr(A, E, k)) for k in range(-int(1.5 * a.fps), int(1.5 * a.fps) + 1) if abs(k) > 0.32 * a.fps]
    conf = near[lag] - float(np.median(far))
    # calibrated on the lab clips: true pairs 0.07-0.18, wrong audio 0.04, broken lip sync < 0
    verdict = "ok" if conf >= a.min_conf else ("weak" if conf >= 0.03 else "BAD")
    db = 20 * np.log10(env + 1e-9)
    speech = db > db.max() - 30
    mouth_open = apf > np.percentile(apf, 30) + 0.25 * (np.percentile(apf, 95) - np.percentile(apf, 30))
    out = {"video": a.video, "audio": a.audio or "(own track)", "sync_conf": round(conf, 3), "corr": round(near[lag], 3),
           "lag_ms": int(round(1000 * lag / a.fps)), "face_frames": round(float(valid.mean()), 2),
           "mouth_still_in_speech": round(float(np.mean(~mouth_open[speech])) if speech.any() else 0.0, 2),
           "verdict": verdict}
    print(json.dumps(out))
    sys.exit(0 if verdict == "ok" else 1)


def cmd_boxes(a):
    frames = video_frames(a.file, a.fps) if a.file.lower().endswith(VID) else [(0.0, read_image(a.file))]
    out = []
    for t, rgb in frames:
        h, w = rgb.shape[:2]
        bx = []
        for lm in faces(rgb):
            x0, y0 = lm.min(0)
            x1, y1 = lm.max(0)
            pad = 0.15 * (y1 - y0)  # landmarks stop at the brow line: pad to cover hair and chin
            bx.append([round(max(0, x0 - pad) / w, 4), round(max(0, y0 - 2 * pad) / h, 4),
                       round(min(w, x1 + pad) / w, 4), round(min(h, y1 + pad) / h, 4)])
        out.append({"t": round(t, 3), "faces": bx})
    js = json.dumps({"file": a.file, "fps": a.fps, "frames": out})
    if a.out:
        open(a.out, "w", encoding="utf-8").write(js)
        print(a.out, len(out), "frames")
    else:
        print(js)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("identity")
    p.add_argument("ref")
    p.add_argument("files", nargs="+")
    p.add_argument("--fps", type=float, default=2)
    p.add_argument("--min", type=float, default=0.50, help="same person at or above this median")
    p.add_argument("--lookalike", type=float, default=0.42, help="between this and --min: look-alike, not identity")
    p = sub.add_parser("lipsync")
    p.add_argument("video")
    p.add_argument("--audio")
    p.add_argument("--fps", type=float, default=25)
    p.add_argument("--min-conf", type=float, default=0.06)
    p = sub.add_parser("boxes")
    p.add_argument("file")
    p.add_argument("--fps", type=float, default=5)
    p.add_argument("--out")
    a = ap.parse_args()
    {"identity": cmd_identity, "lipsync": cmd_lipsync, "boxes": cmd_boxes}[a.cmd](a)


if __name__ == "__main__":
    main()
