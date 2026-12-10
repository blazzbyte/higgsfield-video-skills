#!/usr/bin/env python3
"""The narration: one take of the whole script, split into complete phrases with word timings.

The narration is generated through the provider as the WHOLE script in one call (one call costs less than one per
line, and the intonation flows), then split here with local Whisper word times.
  text    PLAN.json                     the text to send: every piece in order, tts_text where given
  split   FULL.mp3 PLAN.json OUTDIR     one file per piece + OUTDIR/words.json (what timeline.py reads)
          [--lang es] [--model small] [--heard heard.json] [--max-wer 0.1]

PLAN.json is the plan (voice.pieces) or a SCRIPT.json:
  {"lines": [{"id": "L1", "text": "A complete sentence."}, ...]}
  A line may add "tts_text" (a spelling the voice says right: "Clod" for "Claude", "u-ese-be" for "USB"): same word
  count as "text", so the timings are the spoken ones and the captions show "text".

split: Whisper's words are aligned to the script (spelling differences and digits vs words are tolerated), each
piece is cut in the middle of the silence around it, and its word times are written in the WRITTEN spelling.
Exit 1 when the take does not say the script (WER above --max-wer): re-record it, never patch words in.
--heard takes words already transcribed (speech_check.py --words-out) instead of running Whisper.

Rule baked in: a line is a COMPLETE phrase: never split a sentence across lines to hit a cut (cut the picture,
not the voice).
"""
import argparse, difflib, json, os, subprocess, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")  # a stale HF_TOKEN must not break the model download

def script_lines(path):
    d = json.load(open(path, encoding="utf-8"))
    return d["voice"]["pieces"] if "voice" in d else d["lines"]


def cmd_text(a):
    print(" ".join(ln.get("tts_text", ln["text"]) for ln in script_lines(a.plan)))


def align(script, heard):
    """script: [(piece, spoken, written)], heard: [{w, start, end}] → start/end per script word.
    Words matched in order; a run the recogniser wrote differently ("35" for "treinta y cinco") shares the time of
    what was heard in its place, in proportion to its length; a word not heard at all sits between its neighbours."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from speech_check import norm, plain
    key = lambda w: plain((norm(w) or [""])[0])
    a, b = [key(s[1]) for s in script], [key(h["w"]) for h in heard]
    times = [None] * len(script)
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                times[i1 + k] = (heard[j1 + k]["start"], heard[j1 + k]["end"])
        elif op == "replace":
            t0, t1 = heard[j1]["start"], heard[j2 - 1]["end"]
            lens = [max(1, len(script[i][1])) for i in range(i1, i2)]
            acc = t0
            for i, n in zip(range(i1, i2), lens):
                d = (t1 - t0) * n / sum(lens)
                times[i] = (acc, acc + d)
                acc += d
    for i, tm in enumerate(times):  # deleted words: a zero-length slot between the neighbours
        if tm is None:
            prev = next((times[k][1] for k in range(i - 1, -1, -1) if times[k]), 0.0)
            times[i] = (prev, prev)
    return times


def cmd_split(a):
    lines = script_lines(a.plan)
    script = []
    for ln in lines:
        written, spoken = ln["text"].split(), ln.get("tts_text", ln["text"]).split()
        if len(spoken) != len(written):
            print(f"{ln['id']}: tts_text has {len(spoken)} words, text {len(written)}: captions keep the spoken words",
                  file=sys.stderr)
            written = spoken
        script += [(ln["id"], s, w) for s, w in zip(spoken, written)]
    if a.heard:
        heard = json.load(open(a.heard, encoding="utf-8"))
        heard = heard[0]["words"] if heard and "words" in heard[0] else heard
    else:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from speech_check import load_audio
        from faster_whisper import WhisperModel
        segs, _ = WhisperModel(a.model, device="cpu", compute_type="int8").transcribe(
            load_audio(a.full), language=a.lang, word_timestamps=True, vad_filter=False)
        heard = [{"w": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)} for s in segs for w in s.words or []]
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from speech_check import norm, wer
    said = norm(" ".join(h["w"] for h in heard))  # the recogniser may write either form ("u-ese-be" / "USB"): best of both
    e, diffs = min((wer(norm(" ".join(s[k] for s in script)), said) for k in (1, 2)), key=lambda r: r[0])
    for d in diffs:
        print(f"  {'benign ' if d.get('benign') else ''}{d['op']}: «{d['expected']}» heard «{d['heard']}»", file=sys.stderr)
    if e > a.max_wer:
        sys.exit(f"WER {e:.3f} > {a.max_wer}: the take does not say the script. Re-record it.")
    times = align(script, heard)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", a.full],
                               capture_output=True, text=True).stdout.strip() or 0)
    spans, k = [], 0
    for ln in lines:
        n = sum(1 for s in script if s[0] == ln["id"])
        spans.append((ln, list(range(k, k + n))))
        k += n
    cuts = [max(0.0, times[spans[0][1][0]][0] - 0.25)]
    for (l0, i0), (l1, i1) in zip(spans, spans[1:]):
        cuts.append((times[i0[-1]][1] + times[i1[0]][0]) / 2)
    cuts.append(min(dur, times[spans[-1][1][-1]][1] + 0.5) if dur else times[spans[-1][1][-1]][1] + 0.5)
    os.makedirs(a.outdir, exist_ok=True)
    allw = []
    for n, (ln, idx) in enumerate(spans):
        c0, c1 = cuts[n], cuts[n + 1]
        out = os.path.join(a.outdir, f"{ln['id']}.wav")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", a.full, "-ss", f"{c0:.3f}", "-to", f"{c1:.3f}",
                        "-ac", "1", "-ar", "44100", out], check=True)
        ws = [{"w": script[i][2], "start": round(times[i][0] - c0, 3), "end": round(times[i][1] - c0, 3)} for i in idx]
        json.dump({"id": ln["id"], "text": ln["text"], "words": ws},
                  open(os.path.join(a.outdir, f"{ln['id']}.json"), "w", encoding="utf-8"), ensure_ascii=False)
        allw.append({"id": ln["id"], "file": out, "words": ws})
        print(f"{ln['id']}: {len(ws)} words, {c1 - c0:.2f} s")
    json.dump(allw, open(os.path.join(a.outdir, "words.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"WER {e:.3f} · {len(lines)} pieces → {os.path.join(a.outdir, 'words.json')}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("text")
    p.add_argument("plan")
    p = sub.add_parser("split")
    p.add_argument("full")
    p.add_argument("plan")
    p.add_argument("outdir")
    p.add_argument("--lang")
    p.add_argument("--model", default="small")
    p.add_argument("--heard")
    p.add_argument("--max-wer", type=float, default=0.1)
    a = ap.parse_args()
    {"text": cmd_text, "split": cmd_split}[a.cmd](a)


if __name__ == "__main__":
    main()
