#!/usr/bin/env python3
"""Spend ledger with hard gates: every paid generation goes through `check` BEFORE it is submitted.

Project files (in --project DIR, default: current directory):
  budget.json   phases, caps and approvals (written by `init`, `approve`, or by the planning skill)
  ledger.json   one entry per paid call: estimate, real cost, status, job id, asset, balance after

Commands
  init      --total 400 --phase refs:40 --phase frames:60 --phase clips:300 [--warn 0.8] [--max-attempts 2]
            with the planner's budget.json already there: keeps it and only ADDS missing phases (--phase fix:10)
  approve   PHASE [PHASE ...] [--by user]          mark phases as approved by the user
  check     --phase P --item SH03 --model kling3_0 --settings "pro,5s,9:16" --est 8.75 [--attempt 2] [--ok-over-warn]
            exit 0 = OK (prints the ledger id) · 2 = BLOCKED · 3 = ASK the user first (past the phase's
            "planned" spend from the estimate, i.e. into the retry margin; without "planned": warn × cap)
  check-batch --phase P --file batch.json [--ok-over-warn]
            all-or-nothing gate for a list [{item, model, settings, est, attempt?}]; prints one id per item
  record    --id N --status ok|rejected|failed|refunded|cancelled [--cost X] [--job UUID] [--asset PATH] [--balance B] [--note TXT]
  report    [--json]
  reconcile --balance-start B0 --balance-now B1     compares the ledger with the provider balance delta

Rules enforced: phase must be approved; phase cap; total cap; max attempts per item; ask past the planned spend.
Refunded / cancelled / failed-without-charge entries count 0. Pending entries count their estimate.
"""
import argparse, datetime, json, os, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

COUNT_ZERO = {"refunded", "cancelled"}


def paths(project):
    return os.path.join(project, "budget.json"), os.path.join(project, "ledger.json")


def load(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def committed(e):
    if e["status"] in COUNT_ZERO:
        return 0.0
    return e["cost"] if e["cost"] is not None else e["est"]


def spent(led, phase=None):
    return sum(committed(e) for e in led if phase is None or e["phase"] == phase)


def attempts(led, phase, item):
    return sum(1 for e in led if e["phase"] == phase and e["item"] == item and e["status"] not in COUNT_ZERO)


def gate(cfg, led, phase, items, ok_over_warn):
    """items: list of dicts with item, est. Returns (code, message)."""
    ph = cfg["phases"].get(phase)
    if ph is None:
        return 2, f"BLOCKED: unknown phase '{phase}'. Known: {', '.join(cfg['phases'])}"
    if not ph.get("approved"):
        return 2, f"BLOCKED: phase '{phase}' is not approved by the user (run: ledger.py approve {phase})."
    add = sum(float(i["est"]) for i in items)
    acc_phase, acc_total = spent(led, phase) + add, spent(led) + add
    if acc_phase > ph["cap"] + 1e-9:
        return 2, f"BLOCKED: phase '{phase}' would reach {acc_phase:g} > cap {ph['cap']:g}."
    if acc_total > cfg["total_cap"] + 1e-9:
        return 2, f"BLOCKED: total would reach {acc_total:g} > total cap {cfg['total_cap']:g}."
    maxa = cfg.get("max_attempts", 2)
    seen = {}
    for i in items:
        n = attempts(led, phase, i["item"]) + seen.get(i["item"], 0) + 1
        seen[i["item"]] = seen.get(i["item"], 0) + 1
        if n > maxa:
            return 2, f"BLOCKED: item '{i['item']}' would be attempt {n} > max {maxa}. Ask the user before retrying."
    # ask when the spend goes past what the plan priced (the retry margin starts there), not at a fixed % of the cap:
    # a cap that sits close to the plan would otherwise ask before every call
    limit = ph["planned"] if ph.get("planned") is not None else cfg.get("warn", 0.8) * ph["cap"]
    if acc_phase > limit + 1e-9 and not ok_over_warn:
        why = (f"past the {ph['planned']:g} the plan priced (retry margin)" if ph.get("planned") is not None
               else f">= {int(cfg.get('warn', 0.8) * 100)} % of the cap")
        return 3, (f"ASK: phase '{phase}' would reach {acc_phase:g} of {ph['cap']:g}, {why}. "
                   f"Get the user's OK, then re-run with --ok-over-warn.")
    return 0, f"OK {phase}: {acc_phase:g}/{ph['cap']:g} · total {acc_total:g}/{cfg['total_cap']:g}"


def add_entries(led, phase, items):
    ids = []
    now = datetime.datetime.now().isoformat(timespec="seconds")
    for i in items:
        e = {"id": len(led) + 1, "t": now, "phase": phase, "item": i["item"],
             "attempt": int(i.get("attempt") or attempts(led, phase, i["item"]) + 1),
             "model": i.get("model", ""), "settings": i.get("settings", ""), "est": float(i["est"]),
             "cost": None, "status": "pending", "job": None, "asset": None, "balance": None, "note": ""}
        led.append(e)
        ids.append(e["id"])
    return ids


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=os.environ.get("VP_PROJECT", "."))
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init")
    p.add_argument("--total", type=float)
    p.add_argument("--phase", action="append", default=[], help="name:cap")
    p.add_argument("--warn", type=float, default=0.8)
    p.add_argument("--max-attempts", type=int, default=2)
    p = sub.add_parser("approve")
    p.add_argument("phases", nargs="+")
    p.add_argument("--by", default="user")
    p = sub.add_parser("check")
    for k in ("phase", "item", "model", "settings"):
        p.add_argument(f"--{k}", required=True)
    p.add_argument("--est", type=float, required=True)
    p.add_argument("--attempt", type=int)
    p.add_argument("--ok-over-warn", action="store_true")
    p = sub.add_parser("check-batch")
    p.add_argument("--phase", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--ok-over-warn", action="store_true")
    p = sub.add_parser("record")
    p.add_argument("--id", type=int, required=True)
    p.add_argument("--status", required=True, choices=["ok", "rejected", "failed", "refunded", "cancelled", "generated"])
    p.add_argument("--cost", type=float)
    p.add_argument("--job")
    p.add_argument("--asset")
    p.add_argument("--balance", type=float)
    p.add_argument("--note")
    p = sub.add_parser("report")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("reconcile")
    p.add_argument("--balance-start", type=float, required=True)
    p.add_argument("--balance-now", type=float, required=True)
    a = ap.parse_args()

    bpath, lpath = paths(a.project)
    os.makedirs(a.project, exist_ok=True)
    cfg = load(bpath, None)
    led = load(lpath, [])

    if a.cmd == "init":
        if cfg is not None:  # the planner's budget.json: keep it, add only the phases it does not have
            added = []
            for spec in a.phase or []:
                name, cap = spec.split(":")
                if name not in cfg["phases"]:
                    cfg["phases"][name] = {"cap": float(cap), "approved": False}
                    cfg["total_cap"] += float(cap)
                    added.append(f"{name}={float(cap):g}")
            save(bpath, cfg)
            caps = ", ".join(k + "=" + format(v["cap"], "g") for k, v in cfg["phases"].items())
            print(f"budget.json from the plan: total {cfg['total_cap']:g}, phases {caps}"
                  + (f" (added {', '.join(added)}: the user approves them like any phase)" if added else ""))
            return
        if a.total is None or not a.phase:
            sys.exit("no budget.json yet: init needs --total and at least one --phase NAME:CAP")
        phases = {}
        for spec in a.phase:
            name, cap = spec.split(":")
            phases[name] = {"cap": float(cap), "approved": False}
        save(bpath, {"total_cap": a.total, "warn": a.warn, "max_attempts": a.max_attempts, "phases": phases})
        caps = ", ".join(k + "=" + format(v["cap"], "g") for k, v in phases.items())
        print(f"budget.json: total {a.total:g}, phases {caps}")
        return
    if cfg is None:
        sys.exit(f"No budget.json in {a.project}. Run init first (or let the planning skill write it).")

    if a.cmd == "approve":
        for ph in a.phases:
            if ph not in cfg["phases"]:
                sys.exit(f"Unknown phase {ph}")
            cfg["phases"][ph].update(approved=True, approved_by=a.by,
                                     approved_at=datetime.datetime.now().isoformat(timespec="seconds"))
        save(bpath, cfg)
        print("approved:", ", ".join(a.phases))
    elif a.cmd in ("check", "check-batch"):
        if a.cmd == "check":
            items = [{"item": a.item, "model": a.model, "settings": a.settings, "est": a.est, "attempt": a.attempt}]
        else:
            items = load(a.file, None)
            if not isinstance(items, list) or not items:
                sys.exit("batch file must hold a non-empty JSON list")
        code, msg = gate(cfg, led, a.phase, items, a.ok_over_warn)
        print(msg)
        if code:
            sys.exit(code)
        ids = add_entries(led, a.phase, items)
        save(lpath, led)
        for i, n in zip(items, ids):
            print(f"id={n} {i['item']} est {float(i['est']):g}")
    elif a.cmd == "record":
        e = next((x for x in led if x["id"] == a.id), None)
        if e is None:
            sys.exit(f"No ledger id {a.id}")
        e["status"] = a.status
        if a.cost is not None:
            e["cost"] = a.cost
        elif a.status in COUNT_ZERO:
            e["cost"] = 0.0
        for k in ("job", "asset", "balance", "note"):
            v = getattr(a, k)
            if v is not None:
                e[k] = v
        save(lpath, led)
        print(f"id={a.id} {e['item']}: {e['status']} cost={e['cost']} · phase {e['phase']} {spent(led, e['phase']):g}")
    elif a.cmd == "report":
        rows = {k: {"cap": v["cap"], "approved": v.get("approved", False), "spent": round(spent(led, k), 3),
                    "pending": sum(1 for e in led if e["phase"] == k and e["status"] == "pending")}
                for k, v in cfg["phases"].items()}
        out = {"phases": rows, "total_spent": round(spent(led), 3), "total_cap": cfg["total_cap"], "calls": len(led)}
        if a.json:
            print(json.dumps(out, indent=1))
            return
        print(f"{'phase':12} {'approved':8} {'spent':>9} {'cap':>8} pending")
        for k, r in rows.items():
            print(f"{k:12} {str(r['approved']):8} {r['spent']:9g} {r['cap']:8g} {r['pending']}")
        print(f"{'TOTAL':12} {'':8} {out['total_spent']:9g} {cfg['total_cap']:8g}  ({len(led)} calls)")
    elif a.cmd == "reconcile":
        delta = round(a.balance_start - a.balance_now, 3)
        mine = round(sum(committed(e) for e in led), 3)
        pend = [e["id"] for e in led if e["status"] == "pending"]
        print(f"provider delta {delta:g} · ledger {mine:g} · difference {delta - mine:+g}")
        if pend:
            print(f"pending entries (estimate counted): {pend}")
        if abs(delta - mine) > 0.01:
            print("MISMATCH: check refunds, failed jobs and calls made outside the ledger (provider transactions).")
            sys.exit(1)
        print("OK: ledger matches the provider balance.")


if __name__ == "__main__":
    main()
