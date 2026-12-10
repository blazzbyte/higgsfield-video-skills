#!/usr/bin/env python3
"""Live model catalog + price book. Never trust a hard-coded model list: providers add, rename and reprice weekly.

  build  DUMP.json [DUMP.json ...] [--out catalog.json]
         DUMP = what the provider returned when listing models, saved verbatim:
           MCP:  models_explore(action="list", type="video"|"image"|"audio", limit=100), every page
           CLI:  higgsfield model list --json > dump.json
  table  [--catalog catalog.json] [--type video] [--need start_image,end_image,audio_references,audio] [--md]
         capability table for choosing a model (durations, resolutions, native audio, frame/ref inputs)
  diff   OLD.json NEW.json            models added / removed / parameters changed since the last plan
  price-add  --model ID --credits N [--seconds S] [--settings "720p,audio"] [--quote-ref REF] [--book prices.json]
         record a quote; per-second price is stored when --seconds is given
  price-table [--book prices.json]   what one second (video) or one image costs, newest quote first

Capability flags are read from the provider's own parameter and media-role descriptions, so a new model shows
up correctly without editing this file.
"""
import argparse, datetime, json, os, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


def items_of(obj):
    if isinstance(obj, list):
        return obj
    for k in ("items", "models", "data", "results"):
        if isinstance(obj, dict) and isinstance(obj.get(k), list):
            return obj[k]
    return []


def summarize(it):
    params = {p.get("name"): p for p in it.get("parameters", []) if isinstance(p, dict)}
    roles = sorted({r for m in it.get("medias", []) for r in (m.get("roles") or [])})
    dur = params.get("duration", {})
    if dur.get("options"):
        durations = [min(dur["options"]), max(dur["options"])]
    elif "min" in dur or "max" in dur:
        durations = [max(1, dur.get("min", 1)), dur.get("max")]
    else:
        durations = None
    res = None
    for k in ("resolution", "quality"):
        if params.get(k, {}).get("options"):
            res = params[k]["options"]
            break
    audio = None
    for k in ("generate_audio", "sound"):
        if k in params:
            audio = {"param": k, "default": params[k].get("default"), "options": params[k].get("options")}
    if audio is None and "audio" in (it.get("tags") or []) and (it.get("output_type") or it.get("type")) == "video":
        audio = {"param": None, "default": "always on (tag 'audio')", "options": None}
    modes = params.get("mode", {}).get("options")
    return {
        "id": it.get("id"), "name": it.get("name"), "provider": it.get("provider_name"),
        "type": it.get("output_type") or it.get("type"), "purpose": (it.get("purpose") or "")[:200],
        "description": (it.get("description") or "")[:200], "durations": durations, "resolutions": res,
        "modes": modes, "native_audio": audio, "roles": roles, "aspect_ratios": it.get("aspect_ratios"),
        "tags": it.get("tags", []), "params": sorted(params),
        "draft": "draft" in params,
    }


def cmd_build(a):
    models = {}
    for path in a.dumps:
        obj = json.load(open(path, encoding="utf-8"))
        for it in items_of(obj):
            if it.get("id"):
                models[it["id"]] = summarize(it)
    out = {"built": datetime.datetime.now().isoformat(timespec="seconds"), "sources": a.dumps,
           "models": dict(sorted(models.items()))}
    json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    by = {}
    for m in models.values():
        by[m["type"]] = by.get(m["type"], 0) + 1
    print(f"{a.out}: {len(models)} models " + ", ".join(f"{k}={v}" for k, v in sorted(by.items(), key=str)))


def cmd_table(a):
    cat = json.load(open(a.catalog, encoding="utf-8"))["models"]
    need = [x for x in (a.need or "").split(",") if x]
    rows = []
    for m in cat.values():
        if a.type and m["type"] != a.type:
            continue
        caps = set(m["roles"]) | ({"audio"} if m["native_audio"] else set())
        if any(n not in caps for n in need):
            continue
        rows.append(m)
    hdr = ["id", "durations", "res", "audio", "inputs", "purpose"]
    lines = []
    for m in rows:
        lo, hi = (m["durations"] or [None, None])
        d = "-" if lo is None else (f"{lo}-{hi}s" if hi else f"{lo}s+")
        r = "/".join(map(str, m["resolutions"])) if m["resolutions"] else "-"
        au = "yes" if m["native_audio"] else "-"
        ins = ",".join(x.replace("_references", "_refs").replace("_image", "") for x in m["roles"]) or "text"
        lines.append([m["id"], d, r, au, ins, (m["purpose"] or m["description"])[:70]])
    if a.md:
        print("| " + " | ".join(hdr) + " |\n|" + "---|" * len(hdr))
        for l in lines:
            print("| " + " | ".join(l) + " |")
    else:
        for l in lines:
            print("  ".join(l))
    print(f"({len(lines)} models)", file=sys.stderr)


def cmd_diff(a):
    old = json.load(open(a.old, encoding="utf-8"))["models"]
    new = json.load(open(a.new, encoding="utf-8"))["models"]
    added, removed = sorted(set(new) - set(old)), sorted(set(old) - set(new))
    changed = [k for k in set(old) & set(new) if old[k]["params"] != new[k]["params"] or old[k]["roles"] != new[k]["roles"]]
    print(json.dumps({"added": added, "removed": removed, "changed": sorted(changed)}, indent=1))


def cmd_price_add(a):
    book = json.load(open(a.book, encoding="utf-8")) if os.path.exists(a.book) else {"quotes": []}
    q = {"t": datetime.datetime.now().isoformat(timespec="seconds"), "model": a.model, "settings": a.settings,
         "credits": a.credits, "seconds": a.seconds, "quote_ref": a.quote_ref}
    if a.seconds:
        q["per_second"] = round(a.credits / a.seconds, 4)
    book["quotes"].append(q)
    json.dump(book, open(a.book, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(q))


def cmd_price_table(a):
    book = json.load(open(a.book, encoding="utf-8"))
    seen = {}
    for q in reversed(book["quotes"]):
        seen.setdefault((q["model"], q.get("settings") or ""), q)
    print("| model | settings | credits | seconds | per second | quoted |\n|---|---|---|---|---|---|")
    for (m, s), q in sorted(seen.items()):
        print(f"| {m} | {s} | {q['credits']:g} | {q.get('seconds') or '-'} | {q.get('per_second', '-')} | {q['t'][:10]} |")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("build")
    p.add_argument("dumps", nargs="+")
    p.add_argument("--out", default="catalog.json")
    p = sub.add_parser("table")
    p.add_argument("--catalog", default="catalog.json")
    p.add_argument("--type")
    p.add_argument("--need")
    p.add_argument("--md", action="store_true")
    p = sub.add_parser("diff")
    p.add_argument("old")
    p.add_argument("new")
    p = sub.add_parser("price-add")
    p.add_argument("--model", required=True)
    p.add_argument("--credits", type=float, required=True)
    p.add_argument("--seconds", type=float)
    p.add_argument("--settings", default="")
    p.add_argument("--quote-ref")
    p.add_argument("--book", default="prices.json")
    p = sub.add_parser("price-table")
    p.add_argument("--book", default="prices.json")
    a = ap.parse_args()
    {"build": cmd_build, "table": cmd_table, "diff": cmd_diff, "price-add": cmd_price_add,
     "price-table": cmd_price_table}[a.cmd](a)


if __name__ == "__main__":
    main()
