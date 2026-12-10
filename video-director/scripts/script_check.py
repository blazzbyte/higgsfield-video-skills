#!/usr/bin/env python3
"""Check a voice script before anything is recorded: complete phrases, pace, length, hook, AI tells, sourced facts.

  script_check.py plan.json                       reads voice.pieces, brief.language, brief.duration_s, factual
  script_check.py script.txt --lang es --duration 30   one piece per paragraph (blank line between pieces)
  [--rate 2.6] [--gap 0.45] [--json]

Each piece is recorded and played WHOLE (never split by a cut, never sped up), so it must be a complete sentence.
Estimated length = words / rate (words per second; defaults: es 2.6, en 2.7, else 2.6) + a gap between pieces.
Exit 1 on errors (incomplete phrase, script longer than the video, facts without sources in a factual plan).
"""
import argparse, json, re, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

RATES = {"es": 2.6, "en": 2.7, "pt": 2.6, "fr": 2.7, "it": 2.6, "de": 2.4}
FAST = {"es": 3.2, "en": 3.4}
TELLS = {
    "es": ["en el mundo actual", "sumérgete", "sin más preámbulos", "cabe destacar", "es importante destacar",
           "en conclusión", "un viaje fascinante", "descubre cómo", "en este video", "no te lo pierdas",
           "estoy obsesionad", "cambia las reglas del juego", "a otro nivel"],
    "en": ["in today's world", "let's dive in", "dive into", "delve", "unlock the", "elevate your", "game changer",
           "it's important to note", "in conclusion", "i'm obsessed", "a testament to", "buckle up", "in this video"],
}
GREETINGS = ("hola", "hi ", "hey", "buenas", "hello")
NUM_WORDS = r"\b(mil|millones|millón|cientos|por ciento|percent|million|billion|thousand|hundred)\b"


def pieces_from(a):
    if a.source.endswith(".json"):
        plan = json.load(open(a.source, encoding="utf-8"))
        b = plan.get("brief", {})
        ps = [(p.get("id", f"P{i+1}"), p["text"], p.get("target_s")) for i, p in enumerate(plan["voice"]["pieces"])]
        return ps, a.lang or b.get("language", "es"), a.duration or b.get("duration_s"), plan.get("factual", {}), \
            b.get("duration_mode", "max")
    text = open(a.source, encoding="utf-8").read()
    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    return [(f"P{i+1}", p, None) for i, p in enumerate(paras)], a.lang or "es", a.duration, {}, "max"


def words(t):
    return re.findall(r"[\wÀ-ÿ'’-]+", t)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--lang")
    ap.add_argument("--duration", type=float)
    ap.add_argument("--rate", type=float)
    ap.add_argument("--gap", type=float, default=0.45)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    ps, lang, duration, factual, mode = pieces_from(a)
    rate = a.rate or RATES.get(lang, 2.6)
    errors, warns, rows = [], [], []
    for pid, text, target in ps:
        t = text.strip()
        n = len(words(t))
        est = n / rate
        rows.append({"id": pid, "words": n, "est_s": round(est, 2), "target_s": target})
        if not re.search(r"[.!?…][\"'»”)]*$", t):
            errors.append(f"{pid}: not a complete sentence (must end in . ! ? …): «{t[-40:]}»")
        if t and not re.match(r"[\"'«“¿¡(]*[A-ZÁÉÍÓÚÑÜ0-9]", t):
            warns.append(f"{pid}: starts in lower case: a fragment of another phrase?")
        if n > 32:
            warns.append(f"{pid}: {n} words (~{est:.1f}s): long for one piece; split into two complete sentences")
        low = " " + t.lower() + " "
        for tell in TELLS.get(lang, []) + (TELLS["en"] if lang != "en" else []):
            if tell in low:
                warns.append(f"{pid}: sounds AI-written («{tell}»): say it plainly")
        if re.search(r"\d+[/.,:]\d+|%|\bkm²|\bm²|\$|€", t):
            warns.append(f"{pid}: symbols or decimals ({', '.join(re.findall(r'[0-9]+[/.,:][0-9]+|%|km²|m²|[$€]', t))}): "
                         "spell them as they must be SAID; the captions can show digits")
    # repeated 4-grams across pieces
    seen = {}
    for pid, text, _ in ps:
        w = [x.lower() for x in words(text)]
        for i in range(len(w) - 3):
            g = " ".join(w[i:i + 4])
            if g in seen and seen[g] != pid:
                warns.append(f"{pid}: repeats «{g}» from {seen[g]}")
            seen.setdefault(g, pid)
    total_words = sum(r["words"] for r in rows)
    total_est = sum(r["est_s"] for r in rows) + a.gap * max(0, len(rows) - 1)
    if rows:
        first = rows[0]
        if first["est_s"] > 2.6:
            warns.append(f"hook: the first piece takes ~{first['est_s']}s; open with a line under 2.5 s")
        if ps[0][1].strip().lower().startswith(GREETINGS):
            warns.append("hook: opens with a greeting; fine for a vlog, weak for an ad or a story")
    if duration:
        if total_est > duration:
            errors.append(f"script needs ~{total_est:.1f}s at {rate} words/s but the video is {duration}s: cut words")
        elif mode == "max" and total_est < 0.55 * duration:
            warns.append(f"script fills only ~{total_est:.1f}s of {duration}s: fine for music-led pieces, thin for narration")
        pace = total_words / max(1e-6, duration)
        if pace > FAST.get(lang, 3.3):
            warns.append(f"pace {pace:.2f} words/s over the whole video: too fast to follow")
    # targets: does each piece fit before the next one starts?
    for (r, nxt) in zip(rows, rows[1:]):
        if r["target_s"] is not None and nxt["target_s"] is not None:
            room = nxt["target_s"] - r["target_s"] - 0.2
            if r["est_s"] > room:
                warns.append(f"{r['id']}: ~{r['est_s']}s does not fit before {nxt['id']} (room {room:.1f}s)")
    if factual.get("is_factual"):
        claims = [pid for pid, text, _ in ps if re.search(r"\d", text) or re.search(NUM_WORDS, text.lower())]
        if not factual.get("sources"):
            errors.append(f"factual plan without sources; pieces with figures: {claims or 'none'}")
        elif claims:
            warns.append(f"pieces with figures {claims}: each figure must match a source in factual.sources")
    out = {"language": lang, "rate": rate, "pieces": rows, "total_words": total_words,
           "est_seconds": round(total_est, 2), "duration": duration, "errors": errors, "warnings": warns}
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        for r in rows:
            print(f"{r['id']:5} {r['words']:3} words ~{r['est_s']:5.2f}s" + (f"  (at {r['target_s']}s)" if r['target_s'] is not None else ""))
        print(f"TOTAL {total_words} words ~{total_est:.1f}s" + (f" of {duration}s" if duration else ""))
        for e in errors:
            print("ERROR", e)
        for w in warns:
            print("WARN ", w)
        print("OK" if not errors else "FIX THE ERRORS")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
