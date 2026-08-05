#!/usr/bin/env python3
"""
ClawRouter v0 — cheapest-capable-model router for Mohammed's prefunded API stack.

WHY THIS EXISTS
---------------
Mission constraint: hard cap of $200/month across ALL API spend (see MISSION.md /
STACK.md). "ClawRouter-style efficient model routing" is a seeded future project.
This is its v0: a single source of truth for *which model to call for a given task
at the lowest price that still does the job*, so scheduled tasks (and Mohammed) stop
guessing and stop over-paying on frontier models for cheap work.

SEED DATA (Ben's Bites, Aug 4 2026 issue "80% cheaper GPT" + STACK.md accounts):
  - GPT-5.6 Luna dropped 80%: now $0.20/$1.20 per M in/out. Luna at max thinking
    effort ~= GPT-5.4 xhigh (the best model ~4 months ago) at 8% of the cost.
  - DeepSeek V4 Flash: $0.14/$0.28 per M, 1M-token context — new price floor,
    cheaper than Luna. Mohammed already funds a DeepSeek account.
  - Qwen3.8-Max: 2.4T params, ~frontier for coding/professional work, $2/$6 per M.
    Mohammed already funds a Qwen account. (Open weights + a 27B were promised next week.)

Prices are per MILLION tokens (USD), input/output. UPDATE the MODELS table when
Ben's Bites or a provider changes pricing — that is the only maintenance this needs.

USAGE
-----
  python3 clawrouter.py --table                 # show the full routing table
  python3 clawrouter.py --task research         # cheapest model that can do "research"
  python3 clawrouter.py --task code --top 3     # top 3 cheapest capable options
  python3 clawrouter.py --task longcontext
  python3 clawrouter.py --task cheap-bulk --estimate 2000000 500000
        # cheapest bulk model + projected cost for 2M in / 500k out tokens

TASK CLASSES
------------
  chat        day-to-day chat, drafting, summaries, reading/writing files
  research    web research, synthesis, multi-source reasoning
  code        building/refactoring code (needs strong coding capability)
  longcontext jobs needing a very large context window (>=200k tokens)
  cheap-bulk  high-volume, low-stakes token crunching where quality floor is low
  vision      image/video generation or understanding
"""

import argparse
import sys

# ---------------------------------------------------------------------------
# ROUTING TABLE — the only thing to maintain. Prices = USD per 1M tokens.
# capabilities: task classes this model is "good enough" for.
# quality: rough tie-breaker within a capability (higher = better), 1-10.
# ---------------------------------------------------------------------------
MODELS = [
    {
        "name": "DeepSeek V4 Flash",
        "provider": "DeepSeek",          # Mohammed has a prefunded account
        "in": 0.14, "out": 0.28,
        "context": 1_000_000,
        "capabilities": {"chat", "research", "cheap-bulk", "longcontext"},
        "quality": 6,
        "source": "Ben's Bites 2026-08-04",
    },
    {
        "name": "GPT-5.6 Luna",
        "provider": "OpenRouter/OpenAI",
        "in": 0.20, "out": 1.20,
        "context": 400_000,
        "capabilities": {"chat", "research", "cheap-bulk"},
        "quality": 7,
        "source": "Ben's Bites 2026-08-04 (80% price cut)",
    },
    {
        "name": "GPT-5.6 Luna (max thinking)",
        "provider": "OpenRouter/OpenAI",
        "in": 0.20, "out": 1.20,          # same token price, more tokens burned
        "context": 400_000,
        "capabilities": {"chat", "research"},
        "quality": 8,   # ~GPT-5.4 xhigh at 8% of its cost per Ben's Bites
        "source": "Ben's Bites 2026-08-04",
    },
    {
        "name": "GPT-5.6 Terra",
        "provider": "OpenRouter/OpenAI",
        "in": 0.60, "out": 3.00,          # ~est.; Terra cut 20% this week
        "context": 400_000,
        "capabilities": {"chat", "research", "code"},
        "quality": 8,
        "source": "Ben's Bites 2026-08-04 (20% cut); price est., verify",
    },
    {
        "name": "Qwen3.8-Max",
        "provider": "Qwen",              # Mohammed has a prefunded account
        "in": 2.00, "out": 6.00,
        "context": 256_000,
        "capabilities": {"chat", "research", "code"},
        "quality": 9,   # "close to frontier for coding/professional work"
        "source": "Ben's Bites 2026-08-04",
    },
    {
        "name": "Moonshot (Kimi)",
        "provider": "Moonshot",          # Mohammed has a prefunded account
        "in": 0.60, "out": 2.50,          # ~est.; verify against current Moonshot pricing
        "context": 256_000,
        "capabilities": {"chat", "research", "longcontext"},
        "quality": 7,
        "source": "STACK.md account; price est., verify",
    },
    {
        "name": "MiniMax H3 (video)",
        "provider": "MiniMax",           # Mohammed has a prefunded account
        "in": 0.0, "out": 0.0,            # priced per generation, not per token
        "context": 0,
        "capabilities": {"vision"},
        "quality": 7,
        "source": "Ben's Bites 2026-08-04 (video; open weights promised)",
    },
]

# Monthly spend guardrail (MISSION.md).
MONTHLY_CAP_USD = 200.0


def capable(model, task):
    return task in model["capabilities"]


def blended_price(model):
    """Simple blended $/M assuming a 3:1 input:output ratio (typical agent run)."""
    return (model["in"] * 3 + model["out"]) / 4


def rank(task):
    pool = [m for m in MODELS if capable(m, task)]
    # cheapest first; break ties by higher quality.
    return sorted(pool, key=lambda m: (blended_price(m), -m["quality"]))


def fmt_price(m):
    if m["in"] == 0 and m["out"] == 0:
        return "per-generation"
    return f"${m['in']:.2f}/${m['out']:.2f}"


def print_table():
    hdr = f"{'MODEL':<28}{'PROVIDER':<20}{'IN/OUT $/M':<16}{'CTX':<12}{'GOOD FOR'}"
    print(hdr)
    print("-" * len(hdr))
    for m in sorted(MODELS, key=blended_price):
        ctx = f"{m['context']//1000}k" if m["context"] else "-"
        caps = ",".join(sorted(m["capabilities"]))
        print(f"{m['name']:<28}{m['provider']:<20}{fmt_price(m):<16}{ctx:<12}{caps}")
    print(f"\nMonthly API cap: ${MONTHLY_CAP_USD:.0f} (all providers combined).")


def print_pick(task, top, estimate):
    ranked = rank(task)
    if not ranked:
        print(f"No model tagged for task class '{task}'. "
              f"Valid: chat, research, code, longcontext, cheap-bulk, vision.")
        sys.exit(1)
    print(f"Task '{task}' — cheapest capable model(s):\n")
    for i, m in enumerate(ranked[:top], 1):
        line = (f"{i}. {m['name']} ({m['provider']}) — {fmt_price(m)} per M, "
                f"ctx {m['context']//1000 if m['context'] else 0}k, "
                f"quality {m['quality']}/10")
        print(line)
    best = ranked[0]
    print(f"\n>>> ROUTE TO: {best['name']} via {best['provider']}")
    if estimate:
        tin, tout = estimate
        cost = best["in"] * tin / 1_000_000 + best["out"] * tout / 1_000_000
        runs = int(MONTHLY_CAP_USD / cost) if cost else 0
        print(f"    Projected cost for {tin:,} in / {tout:,} out tokens: ${cost:.4f}")
        print(f"    That is ~{runs:,} such runs before hitting the ${MONTHLY_CAP_USD:.0f} cap.")


def main():
    p = argparse.ArgumentParser(description="ClawRouter v0 — cheapest-capable-model router.")
    p.add_argument("--table", action="store_true", help="print the full routing table")
    p.add_argument("--task", help="task class: chat|research|code|longcontext|cheap-bulk|vision")
    p.add_argument("--top", type=int, default=1, help="show top N cheapest options")
    p.add_argument("--estimate", nargs=2, type=int, metavar=("IN", "OUT"),
                   help="estimate cost for IN input and OUT output tokens")
    args = p.parse_args()

    if args.table or not args.task:
        print_table()
        if not args.task:
            return
        print()
    print_pick(args.task, args.top, args.estimate)


if __name__ == "__main__":
    main()
