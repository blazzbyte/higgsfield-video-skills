#!/usr/bin/env python3
"""Did the clip (or the TTS file) say exactly the approved words? Local ASR, nothing leaves the machine.

  speech_check.py MEDIA [MEDIA ...] --text "Exact approved line." [--lang es] [--model small] [--max-wer 0.1]
  speech_check.py MEDIA --text-file line.txt --words-out words.json [--piece-id C]   (C: timeline.py format)
  speech_check.py CLIP_A CLIP_B ... --voice-ref approved_voice.mp3 [--text ...]

Also lists pauses >= --max-gap and FAILS when one splits a sentence (the phrase-integrity rule).
For every file: transcribes with faster-whisper (word timestamps), normalises both texts (case, accents kept,
punctuation dropped), computes word error rate and lists the differences. Exit 1 if any file is over --max-wer.
Use it on: native-audio video clips (models paraphrase, skip or invent words), TTS takes, and dubbed clips.
--words-out writes word timings usable for karaoke captions when the voice came from the video model itself.
--voice-ref: is it the SAME VOICE as the approved one? Speaker-embedding cosine (WeSpeaker ResNet34, CC-BY-4.0,
downloaded once from Hugging Face). Lab calibration: same voice 0.88-1.0 (draft vs its final, audio-reference
clips, lipsync on our track), re-voiced but close 0.70-0.77, other voices from the same written description
0.36-0.68. Verdicts: same >= 0.80, CLOSE 0.68-0.80 (listen), OTHER below. Needs ~2 s of speech.
Needs: pip install faster-whisper onnxruntime (models are downloaded once from Hugging Face).
"""
import argparse, difflib, json, os, re, subprocess, sys, unicodedata, urllib.request
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")  # a stale HF_TOKEN must not break the model download

CACHE = os.path.expanduser("~/.cache/video-producer/models")
SPK_URL = "https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM/resolve/main/voxceleb_resnet34_LM.onnx"


_ES = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete "
       "dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete "
       "veintiocho veintinueve treinta").split()
_EN = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
       "seventeen eighteen nineteen twenty").split()
NUM = {w: str(i) for i, w in enumerate(_ES)} | {w: str(i) for i, w in enumerate(_EN)} | {"una": "1", "un": "1"}
NUM |= {"cuarenta": "40", "cincuenta": "50", "cien": "100", "mil": "1000", "thirty": "30", "forty": "40",
        "fifty": "50", "hundred": "100", "thousand": "1000"}


def norm(text):
    """Lower-case, drop punctuation, and spell small numbers as digits on BOTH sides ("siete" == "7"):
    ASR writes digits, scripts often spell them out, and that is not an error."""
    t = unicodedata.normalize("NFC", text.lower())
    t = re.sub(r"[^\w\s']", " ", t)
    return [NUM.get(w, w) for w in t.split()]


LETTER = {"b": "be", "c": "ce", "d": "de", "f": "efe", "g": "ge", "h": "hache", "j": "jota", "k": "ka", "l": "ele",
          "m": "eme", "n": "ene", "p": "pe", "q": "cu", "r": "erre", "s": "ese", "t": "te", "v": "uve", "x": "equis",
          "y": "ye", "z": "zeta"}
SIBILANT_NUM = {"6", "7", "60", "70", "600", "700"}  # seis, siete, sesenta…: start with an s sound


def plain(w):
    """Spelling-insensitive form: no accents, the hard c / qu written as k, a final d heard as t
    (vídeo = video, quilómetro = kilómetro, Clod = Klot: names said the Spanish way)."""
    w = "".join(c for c in unicodedata.normalize("NFD", w) if unicodedata.category(c) != "Mn")
    w = re.sub(r"qu(?=[ei])", "k", w)
    w = re.sub(r"c(?=[aoulr])", "k", w)
    return re.sub(r"d$", "t", w)


def as_number(tokens):
    """'30 y 5' (treinta y cinco) → 35, '2 1000' (dos mil) → 2000, '35' → 35; None when the run is not a number."""
    if not tokens or not all(x.isdigit() or x in ("y", "and") for x in tokens) or not any(x.isdigit() for x in tokens):
        return None
    total = cur = 0
    for x in tokens:
        if not x.isdigit():
            continue
        v = int(x)
        if v == 1000:
            total, cur = total + max(cur, 1) * 1000, 0
        elif v == 100 and cur and cur < 100:
            cur *= 100
        else:
            cur += v
    return total + cur


def benign(ref, hyp, i1, i2, j1, j2):
    """Differences that are the recogniser's spelling, not the voice's words. Returns a reason or None."""
    r, h = ref[i1:i2], hyp[j1:j2]
    if [plain(x) for x in r] == [plain(x) for x in h]:
        return "spelling"
    if as_number(r) is not None and as_number(r) == as_number(h):
        return "number"  # "treinta y cinco" written as 35
    if len(r) == 1 and len(h) == 1 and plain(r[0]) == plain(h[0]) + "s" and i2 < len(ref):
        nxt = ref[i2]
        if nxt in SIBILANT_NUM or re.match(r"(s|z|c[ei])", plain(nxt)):
            return "liaison"  # "tienes seis" is spoken as one s
    if r and h and len(r) != len(h):  # merged or split words, letters said by name ("auto B" heard "autobé")
        a = "".join(LETTER.get(x, plain(x)) for x in r)
        b = "".join(plain(x) for x in h)
        if difflib.SequenceMatcher(a=a, b=b).ratio() >= .85:
            return "merged words"
    return None


def wer(ref, hyp):
    sm = difflib.SequenceMatcher(a=ref, b=hyp, autojunk=False)
    errs, diffs = 0, []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op != "equal":
            why = benign(ref, hyp, i1, i2, j1, j2) if op == "replace" else None
            d = {"op": op, "expected": " ".join(ref[i1:i2]), "heard": " ".join(hyp[j1:j2])}
            if why:
                d["benign"] = why  # listed, not counted
            else:
                errs += max(i2 - i1, j2 - j1)
            diffs.append(d)
    return errs / max(1, len(ref)), diffs


def load_audio(path):
    """16 kHz mono float32 via ffmpeg (avoids PyAV version clashes inside faster-whisper)."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def fbank(x, sr=16000, n_mels=80):
    """Kaldi-style log-mel filterbank (25 ms / 10 ms, povey window, pre-emphasis), mean-normalised."""
    import numpy as np
    x = x.astype(np.float64) * 32768
    n = 1 + max(0, (len(x) - 400) // 160)
    fr = np.lib.stride_tricks.as_strided(x, (n, 400), (x.strides[0] * 160, x.strides[0])).copy()
    fr -= fr.mean(axis=1, keepdims=True)
    fr[:, 1:] -= 0.97 * fr[:, :-1]
    fr[:, 0] *= 0.03
    fr *= np.hanning(400) ** 0.85
    spec = np.abs(np.fft.rfft(fr, 512)) ** 2
    mel = lambda f: 1127 * np.log(1 + f / 700)
    edges = np.linspace(mel(20), mel(sr / 2), n_mels + 2)
    bins = mel(np.arange(257) * sr / 512)
    fb = np.zeros((n_mels, 257))
    for m in range(n_mels):
        lo, c, hi = edges[m], edges[m + 1], edges[m + 2]
        fb[m] = np.clip(np.minimum((bins - lo) / (c - lo), (hi - bins) / (hi - c)), 0, None)
    f = np.log(np.maximum(spec @ fb.T, 1.19e-7))
    return (f - f.mean(0)).astype(np.float32)


_spk = None


def voice_embedding(x):
    import numpy as np
    global _spk
    if _spk is None:
        import onnxruntime as ort
        path = os.path.join(CACHE, "wespeaker_resnet34.onnx")
        if not os.path.exists(path):
            os.makedirs(CACHE, exist_ok=True)
            print("downloading speaker model ...", file=sys.stderr)
            urllib.request.urlretrieve(SPK_URL, path + ".part")
            os.replace(path + ".part", path)
        _spk = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
    v = _spk.run(None, {_spk.get_inputs()[0].name: fbank(x)[None]})[0][0]
    return v / (np.linalg.norm(v) + 1e-9)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("media", nargs="+")
    ap.add_argument("--text")
    ap.add_argument("--text-file")
    ap.add_argument("--lang", default=None)
    ap.add_argument("--model", default="small")
    ap.add_argument("--max-wer", type=float, default=0.1)
    ap.add_argument("--words-out")
    ap.add_argument("--max-gap", type=float, default=0.9, help="report pauses at least this long (s)")
    ap.add_argument("--piece-id", help="with --words-out: write a timeline.py words.json entry for this piece id")
    ap.add_argument("--voice-ref", help="approved voice (TTS file, earlier clip): checks it is the same speaker")
    ap.add_argument("--min-voice", type=float, default=0.80)
    a = ap.parse_args()
    expected = a.text if a.text else (open(a.text_file, encoding="utf-8").read() if a.text_file else None)
    ref_voice = voice_embedding(load_audio(a.voice_ref)) if a.voice_ref else None
    from faster_whisper import WhisperModel
    m = WhisperModel(a.model, device="cpu", compute_type="int8")
    bad = 0
    for path in a.media:
        audio = load_audio(path)
        segs, info = m.transcribe(audio, language=a.lang, word_timestamps=True, vad_filter=False)
        words = [{"w": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3), "p": round(w.probability, 3)}
                 for s in segs for w in (s.words or [])]
        heard = " ".join(w["w"] for w in words)
        gaps = []
        for w0, w1 in zip(words, words[1:]):
            g = w1["start"] - w0["end"]
            if g >= a.max_gap:
                inside = not re.search(r"[.!?…:;]$", w0["w"])  # pause inside a sentence breaks the phrase
                gaps.append({"after": w0["w"], "at": w0["end"], "gap_s": round(g, 2), "inside_sentence": inside})
        row = {"file": path, "language": info.language, "heard": heard,
               "speech": [words[0]["start"], words[-1]["end"]] if words else None, "long_pauses": gaps}
        if any(g["inside_sentence"] for g in gaps):
            row["phrase_break"] = "a long pause splits a sentence: re-take or re-time (never stretch a phrase to fit a cut)"
            bad += 1
        if ref_voice is not None:
            sim = float(ref_voice @ voice_embedding(audio))
            row["voice_sim"] = round(sim, 3)
            row["voice"] = "same" if sim >= a.min_voice else ("CLOSE" if sim >= 0.68 else "OTHER")
            bad += row["voice"] != "same"
        if expected:
            e, diffs = wer(norm(expected), norm(heard))
            row.update(wer=round(e, 3), diffs=diffs, verdict="ok" if e <= a.max_wer else "MISMATCH")
            bad += e > a.max_wer
        print(json.dumps(row, ensure_ascii=False))
        if a.words_out and len(a.media) == 1:
            out = [{"id": a.piece_id, "file": path, "words": [{k: w[k] for k in ("w", "start", "end")} for w in words]}] \
                if a.piece_id else words
            json.dump(out, open(a.words_out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
