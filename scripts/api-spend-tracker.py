#!/usr/bin/env python3
"""
api-spend-tracker.py — Mohlt API spend monitor against the $200/month cap.

Inspired by "Headroom" (Ben's Bites, 2026-07-07): a Mac menu-bar app that shows
Claude/Codex usage and spend. This is a dependency-free, terminal-native version
tuned to Mohammed's actual stack and the hard $200/month API cap from MISSION.md.

What it does
------------
- Logs individual spend entries per provider to a simple JSON ledger.
- Computes month-to-date (MTD) spend, per-provider breakdown, the daily burn
  rate, and a straight-line projection to month-end.
- Flags whether the month is trending over the $200 cap and by how much.
- Prints a one-line "menu-bar" summary (for a statusline / cron digest) and,
  optionally, a full breakdown.

Providers seeded from STACK.md: tavily, qwen, moonshot, deepseek, minimax,
plus anthropic (Cowork/Claude Code) and openrouter as catch-alls. Unknown
provider names are accepted and tracked too.

Usage
-----
  # log a charge
  python3 api-spend-tracker.py log --provider deepseek --amount 3.75 --note "debugger-shift-1 research"

  # one-line status (put this in a statusline or the nightly Discord digest)
  python3 api-spend-tracker.py status --line

  # full month breakdown
  python3 api-spend-tracker.py status

  # machine-readable (for Mission Control to ingest)
  python3 api-spend-tracker.py status --json

The ledger defaults to:
  /Users/main/openclaw archive/workspace/logs/api-spend.jsonl
Override with --ledger PATH or the MOHLT_SPEND_LEDGER env var.

Exit code is non-zero (2) when status is run and the month is projected over cap,
so a cron wrapper can alert on it.
"""

import argparse
import json
import os
import sys
from calendar import monthrange
from datetime import date, datetime

CAP = 200.00  # USD/month, hard cap from MISSION.md
DEFAULT_LEDGER = "/Users/main/openclaw archive/workspace/logs/api-spend.jsonl"

KNOWN_PROVIDERS = [
    "anthropic", "openrouter", "tavily", "qwen",
    "moonshot", "deepseek", "minimax",
]


def ledger_path(args):
    return (
        getattr(args, "ledger", None)
        or os.environ.get("MOHLT_SPEND_LEDGER")
        or DEFAULT_LEDGER
    )


def load_entries(path):
    entries = []
    if not os.path.exists(path):
        return entries
    with open(path, "r", encoding="utf-8") as fh:
        for raw in fh:
            raw = raw.strip()
            if not raw:
                continue
            try:
                entries.append(json.loads(raw))
            except json.JSONDecodeError:
                # skip malformed lines rather than crash the digest
                continue
    return entries


def month_key(d):
    return f"{d.year:04d}-{d.month:02d}"


def cmd_log(args):
    path = ledger_path(args)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    when = args.date or date.today().isoformat()
    entry = {
        "date": when,
        "provider": args.provider.lower().strip(),
        "amount": round(float(args.amount), 4),
        "note": args.note or "",
        "logged_at": datetime.now().isoformat(timespec="seconds"),
    }
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    print(f"logged ${entry['amount']:.2f} to {entry['provider']} on {entry['date']}")
    return 0


def summarize(entries, today):
    mk = month_key(today)
    mtd = 0.0
    by_provider = {}
    for e in entries:
        try:
            d = date.fromisoformat(e["date"])
        except (KeyError, ValueError):
            continue
        if month_key(d) != mk:
            continue
        amt = float(e.get("amount", 0) or 0)
        mtd += amt
        p = e.get("provider", "unknown")
        by_provider[p] = by_provider.get(p, 0.0) + amt

    days_in_month = monthrange(today.year, today.month)[1]
    day_of_month = today.day
    burn = mtd / day_of_month if day_of_month else 0.0
    projected = burn * days_in_month
    remaining_budget = CAP - mtd
    days_left = days_in_month - day_of_month
    safe_daily = remaining_budget / days_left if days_left > 0 else remaining_budget

    return {
        "month": mk,
        "mtd": round(mtd, 2),
        "cap": CAP,
        "pct_of_cap": round(100 * mtd / CAP, 1),
        "day_of_month": day_of_month,
        "days_in_month": days_in_month,
        "days_left": days_left,
        "daily_burn": round(burn, 2),
        "projected_month_end": round(projected, 2),
        "projected_over_cap": projected > CAP,
        "projected_overage": round(max(0.0, projected - CAP), 2),
        "remaining_budget": round(remaining_budget, 2),
        "safe_daily_to_stay_under": round(max(0.0, safe_daily), 2),
        "by_provider": {k: round(v, 2) for k, v in sorted(
            by_provider.items(), key=lambda kv: kv[1], reverse=True)},
    }


def render_line(s):
    flag = "🔴" if s["projected_over_cap"] else ("🟡" if s["pct_of_cap"] >= 75 else "🟢")
    return (
        f"{flag} API ${s['mtd']:.0f}/{int(s['cap'])} "
        f"({s['pct_of_cap']:.0f}%) · proj ${s['projected_month_end']:.0f} · "
        f"safe ${s['safe_daily_to_stay_under']:.1f}/day"
    )


def render_full(s):
    lines = []
    lines.append(f"Mohlt API spend — {s['month']} (day {s['day_of_month']}/{s['days_in_month']})")
    lines.append("-" * 52)
    lines.append(f"  Month-to-date : ${s['mtd']:.2f} / ${s['cap']:.2f}  ({s['pct_of_cap']:.1f}% of cap)")
    lines.append(f"  Daily burn    : ${s['daily_burn']:.2f}/day")
    lines.append(f"  Projected EOM : ${s['projected_month_end']:.2f}")
    if s["projected_over_cap"]:
        lines.append(f"  ⚠ TRENDING OVER by ${s['projected_overage']:.2f} — throttle heavy tasks.")
    else:
        lines.append(f"  Headroom      : ${s['remaining_budget']:.2f} left, "
                     f"safe ${s['safe_daily_to_stay_under']:.2f}/day for {s['days_left']} days")
    lines.append("")
    if s["by_provider"]:
        lines.append("  By provider:")
        for p, v in s["by_provider"].items():
            bar = "█" * max(1, int(round(20 * v / max(s["mtd"], 0.01))))
            lines.append(f"    {p:<12} ${v:>7.2f}  {bar}")
    else:
        lines.append("  (no entries logged this month)")
    return "\n".join(lines)


def cmd_status(args):
    entries = load_entries(ledger_path(args))
    today = date.fromisoformat(args.date) if args.date else date.today()
    s = summarize(entries, today)
    if args.json:
        print(json.dumps(s, indent=2))
    elif args.line:
        print(render_line(s))
    else:
        print(render_full(s))
    return 2 if s["projected_over_cap"] else 0


def build_parser():
    p = argparse.ArgumentParser(description="Mohlt API spend tracker vs $200/mo cap")
    p.add_argument("--ledger", help="path to the jsonl ledger")
    sub = p.add_subparsers(dest="cmd", required=True)

    lg = sub.add_parser("log", help="record a spend entry")
    lg.add_argument("--provider", required=True,
                    help="e.g. " + ", ".join(KNOWN_PROVIDERS))
    lg.add_argument("--amount", required=True, type=float, help="USD amount")
    lg.add_argument("--note", default="", help="optional note (task/purpose)")
    lg.add_argument("--date", help="YYYY-MM-DD (default today)")
    lg.set_defaults(func=cmd_log)

    st = sub.add_parser("status", help="show month-to-date status")
    st.add_argument("--line", action="store_true", help="one-line menu-bar summary")
    st.add_argument("--json", action="store_true", help="machine-readable output")
    st.add_argument("--date", help="evaluate as-of YYYY-MM-DD (default today)")
    st.set_defaults(func=cmd_status)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
