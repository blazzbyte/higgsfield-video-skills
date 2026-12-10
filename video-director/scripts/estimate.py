#!/usr/bin/env python3
"""Budget a plan from LIVE quotes, compare alternatives, and write the spend caps the producer enforces.

  estimate.py PLAN.json --prices prices.json [--catalog catalog.json]
              [--retry clips=1.3,frames=1.25,refs=1.2,audio=1.2] [--swap kling3_0=wan3_0 ...] [--md]
              [--write-budget budget.json] [--reserve 0.15]

PLAN.json items (see references/plan-schema.md):
  "jobs": [{"id": "SH03", "phase": "clips", "model": "wan3_0", "settings": "720p,audio", "seconds": 5, "count": 1},
           {"id": "CAST-ana", "phase": "refs", "model": "soul_2", "settings": "2k image", "count": 2}, ...]
Prices come from catalog.py price-add (one quote per model+settings). A job whose model has no quote is listed
under "needs quote" with the call to make; the total is then a LOWER bound and says so.
Audio is part of the budget: the narration (one call for the whole script, quoted with that exact text) and the
music (per second) are jobs in phase "audio". Sound effects come from sfx_kit.py at 0 credits.
Each phase shows its cap and how many retries of its most expensive item fit in the margin above the plan.
Billed seconds respect the model's minimum duration when --catalog is given (a 2 s need on a 3 s-minimum model
costs 3 s). Retries: expected attempts per phase (1.3 = 30 % of items regenerate once).
--swap model_a=model_b re-prices the same plan with another model, for the option table shown to the user.
A "~" after the basis means no quote matched the job's settings exactly (the closest quote of that model was
used): quote that exact request when the difference matters (draft vs 1080p, audio vs silent on some models).
"""
import argparse, json, math, re, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")



def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def price_index(book):
    by_pair, by_model = {}, {}
    for q in book.get("quotes", []):
        by_pair[(q["model"], (q.get("settings") or "").strip())] = q
        by_model.setdefault(q["model"], []).append(q)  # append order: newest last
    return by_pair, by_model


def toks(s):
    return {t for t in re.split(r"[\s,;()]+", (s or "").lower()) if t}


def best_quote(job, pairs, models):
    """Exact model+settings quote, else the same model's quote whose settings share the most words (newest wins a
    tie). Returns (quote, exact?)."""
    st = (job.get("settings") or "").strip()
    if (job["model"], st) in pairs:
        return pairs[(job["model"], st)], True
    cands = models.get(job["model"]) or []
    if not cands:
        return None, False
    want = toks(st)
    best = max(enumerate(cands), key=lambda iq: (len(want & toks(iq[1].get("settings"))), iq[0]))[1]
    return best, not want or want <= toks(best.get("settings"))


def unit_cost(job, pairs, models, cat):
    q, exact = best_quote(job, pairs, models)
    if q is None:
        return None, None
    secs = job.get("seconds")
    if q.get("per_second") and secs:
        lo = None
        if cat and job["model"] in cat and cat[job["model"]].get("durations"):
            lo = cat[job["model"]]["durations"][0]
        billed = max(secs, lo or 0)
        billed = math.ceil(billed - 1e-9)  # providers bill whole seconds
        return q["per_second"] * billed, f"{q['per_second']:g}/s x {billed}s" + ("" if exact else " ~")
    return q["credits"], "per item" + ("" if exact else " ~")


def run(plan, pairs, models, cat, retry, swap):
    rows, missing = [], []
    for j in plan["jobs"]:
        job = dict(j)
        if job["model"] in swap:
            job["model"] = swap[job["model"]]
        c, basis = unit_cost(job, pairs, models, cat)
        n = job.get("count", 1)
        if c is None:
            missing.append(job)
            continue
        r = retry.get(job["phase"], 1.0)
        rows.append({"id": job["id"], "phase": job["phase"], "model": job["model"], "basis": basis, "count": n,
                     "unit": c, "base": round(c * n, 3), "expected": round(c * n * r, 3)})
    phases = {}
    for r in rows:
        p = phases.setdefault(r["phase"], {"base": 0.0, "expected": 0.0, "jobs": 0, "top": (0, "")})
        p["base"] += r["base"]
        p["expected"] += r["expected"]
        p["jobs"] += r["count"]
        p["top"] = max(p["top"], (r["unit"], r["id"]))
    return rows, phases, missing


def caps(phases, reserve):
    """Cap per phase = expected with retries + reserve, and the retries of its priciest item that fit above the plan."""
    out = {}
    for k, p in phases.items():
        cap = math.ceil(p["expected"] * (1 + reserve))
        unit, item = p["top"]
        out[k] = {"cap": cap, "planned": round(p["base"], 2),
                  "retries": int((cap - p["base"] + 1e-9) // unit) if unit else 0, "of": item, "unit": unit}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("--prices", required=True)
    ap.add_argument("--catalog")
    ap.add_argument("--retry", default="clips=1.3,frames=1.25,refs=1.2,audio=1.2")
    ap.add_argument("--swap", action="append", default=[])
    ap.add_argument("--md", action="store_true")
    ap.add_argument("--write-budget")
    ap.add_argument("--reserve", type=float, default=0.15)
    a = ap.parse_args()
    plan = load(a.plan)
    pairs, models = price_index(load(a.prices))
    cat = load(a.catalog)["models"] if a.catalog else None
    retry = {k: float(v) for k, v in (x.split("=") for x in a.retry.split(",") if x)}
    swap = dict(x.split("=") for x in a.swap)
    rows, phases, missing = run(plan, pairs, models, cat, retry, swap)
    total_b = sum(p["base"] for p in phases.values())
    total_e = sum(p["expected"] for p in phases.values())
    cp = caps(phases, a.reserve)
    fit = lambda c: f"{c['retries']} × {round(c['unit'], 2):g} ({c['of']})" if c["unit"] else "-"
    if a.md:
        print("| phase | jobs | base | with retries | cap | retries that fit in the cap |\n|---|---|---|---|---|---|")
        for k, p in phases.items():
            print(f"| {k} | {p['jobs']} | {p['base']:.2f} | {p['expected']:.2f} | {cp[k]['cap']} | {fit(cp[k])} |")
        print(f"| **total** | | **{total_b:.2f}** | **{total_e:.2f}** | **{sum(c['cap'] for c in cp.values())}** | |")
    else:
        for r in rows:
            print(f"{r['id']:14} {r['phase']:8} {r['model']:22} {r['basis']:18} x{r['count']}  {r['base']:8.2f} -> {r['expected']:8.2f}")
        for k, c in cp.items():
            print(f"  {k}: cap {c['cap']}, retries that fit: {fit(c)}")
        print(f"TOTAL base {total_b:.2f} · expected with retries {total_e:.2f}")
    code = [f"{s['id']} ({s.get('technique')})" for s in plan.get("shots", [])
            if s.get("technique") in ("motion", "code_graphic", "stock")]
    if code:
        print(("\n" if a.md else "") + f"code-made shots at 0 credits (rendered locally): {', '.join(code)}")
    approx = [r["id"] for r in rows if r["basis"].endswith("~")]
    if approx:
        print(f"\n~ approximate price (no exact settings quote): {', '.join(approx)}", file=sys.stderr)
    if missing:
        print("\nNEEDS QUOTE (total above is a lower bound):", file=sys.stderr)
        for m in missing:
            print(f"  {m['id']}: estimate cost for model={m['model']} settings='{m.get('settings', '')}'"
                  f" seconds={m.get('seconds')}", file=sys.stderr)
    if a.write_budget:
        ph = {k: {"cap": c["cap"], "planned": c["planned"], "approved": False} for k, c in cp.items()}
        budget = {"total_cap": sum(c["cap"] for c in ph.values()), "warn": 0.8, "max_attempts": 2, "phases": ph,
                  "source": {"plan": a.plan, "prices": a.prices, "swap": swap, "retry": retry, "reserve": a.reserve,
                             "missing_quotes": [m["id"] for m in missing]}}
        json.dump(budget, open(a.write_budget, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"\nwrote {a.write_budget}: total cap {budget['total_cap']} (phases start NOT approved)", file=sys.stderr)
    sys.exit(2 if missing else 0)


if __name__ == "__main__":
    main()
