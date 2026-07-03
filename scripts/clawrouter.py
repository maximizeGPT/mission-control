#!/usr/bin/env python3
"""
ClawRouter — cheapest-capable-model picker for Mohlt's agent stack.

Ben's Bites 2026-07-02 flagged Claude Sonnet 5: benchmarked close to Opus 4.8
on most agent tasks, launch pricing $2/$10 per Mtok until Aug 31, 2026. That
makes "default to Opus" a needless money leak against the $200/mo API cap.
This script encodes the seeded ClawRouter idea: given a task's shape, return
the cheapest model that can still do it, plus an estimated cost.

Run today, no deps:
    python3 clawrouter.py "summarize a newsletter and score items" --tin 9000 --tout 1500
    python3 clawrouter.py "refactor the archtrack tracker daemon" --tier hard --tin 40000 --tout 8000
    python3 clawrouter.py --list

Pricing is USD per 1M tokens, as of 2026-07-03. VERIFY against the provider
console before trusting a number for billing — launch prices expire.
"""
from __future__ import annotations
import argparse, re, sys

# (input $/Mtok, output $/Mtok, capability_ceiling 1-5, note)
MODELS = {
    # Anthropic API
    "claude-sonnet-5":  (2.00, 10.00, 4, "launch price til 2026-08-31; near-Opus on agent tasks"),
    "claude-opus-4-8":  (15.00, 75.00, 5, "top capability; use only when Sonnet 5 falls short"),
    "claude-haiku-4-5":  (1.00,  5.00, 3, "cheap/fast; classification, extraction, short drafts"),
    # Cloud accounts Mohlt already prefunds (~$20 each). Prices approximate.
    "deepseek-v3":      (0.27,  1.10, 3, "cheapest capable; bulk summarize/extract"),
    "qwen-max":         (1.60,  6.40, 4, "strong reasoning alt to Sonnet on some tasks"),
    "moonshot-k2":      (0.60,  2.50, 3, "long-context cheap"),
    "minimax-m2":       (0.30,  1.20, 2, "very cheap; simple transforms only"),
    # Fable 5 is subscription-gated (Cowork plan), capped at 50% of limits til 2026-07-07.
    # Not API-priced -> excluded from cost math; noted for awareness.
}

# Minimum capability tier a task needs. Keyword heuristics -> 1..5.
TIER_KEYWORDS = {
    5: ["architect", "security review", "novel algorithm", "prove", "legal", "high-stakes"],
    4: ["refactor", "design", "multi-step", "debug", "plan", "deck", "pitch", "advisory brief"],
    3: ["draft", "summarize", "rewrite", "score", "classify", "follow-up", "dm", "email"],
    2: ["extract", "format", "reformat", "rename", "tag", "dedupe", "convert"],
}

def infer_tier(task: str) -> int:
    t = task.lower()
    for tier in (5, 4, 3, 2):
        if any(k in t for k in TIER_KEYWORDS[tier]):
            return tier
    return 3  # sensible default: a real drafting/summarizing task

def est_cost(model: str, tin: int, tout: int) -> float:
    pin, pout, _, _ = MODELS[model]
    return (tin / 1_000_000) * pin + (tout / 1_000_000) * pout

def pick(task: str, tier, tin: int, tout: int, anthropic_only: bool):
    need = tier or infer_tier(task)
    pool = {m: v for m, v in MODELS.items() if v[2] >= need}
    if anthropic_only:
        pool = {m: v for m, v in pool.items() if m.startswith("claude-")}
    if not pool:
        pool = MODELS  # nothing meets the bar; fall back to full set
    ranked = sorted(pool, key=lambda m: est_cost(m, tin, tout))
    return need, ranked

def main(argv=None):
    p = argparse.ArgumentParser(description="Pick the cheapest capable model.")
    p.add_argument("task", nargs="?", default="", help="short task description")
    p.add_argument("--tier", type=int, choices=[2,3,4,5], help="override inferred capability need")
    p.add_argument("--tin", type=int, default=8000, help="estimated input tokens")
    p.add_argument("--tout", type=int, default=1500, help="estimated output tokens")
    p.add_argument("--anthropic-only", action="store_true", help="restrict to Claude API models")
    p.add_argument("--list", action="store_true", help="print the pricing table and exit")
    a = p.parse_args(argv)

    if a.list or not a.task:
        print(f"{'model':18} {'$in/Mtok':>9} {'$out/Mtok':>10} {'cap':>4}  note")
        for m,(pin,pout,cap,note) in sorted(MODELS.items(), key=lambda kv: kv[1][0]):
            print(f"{m:18} {pin:9.2f} {pout:10.2f} {cap:>4}  {note}")
        if not a.task:
            return 0

    need, ranked = pick(a.task, a.tier, a.tin, a.tout, a.anthropic_only)
    best = ranked[0]
    bc = est_cost(best, a.tin, a.tout)
    print(f"\nTask: {a.task!r}")
    print(f"Capability needed: tier {need}  (in={a.tin} out={a.tout} tokens)")
    print(f"-> PICK: {best}   ~${bc:.4f}/call   ({MODELS[best][3]})")
    if len(ranked) > 1:
        alt = ranked[1]
        print(f"   next: {alt} ~${est_cost(alt,a.tin,a.tout):.4f}")
    # Show the Opus premium you'd pay by not routing.
    if best != "claude-opus-4-8":
        oc = est_cost("claude-opus-4-8", a.tin, a.tout)
        if oc > 0 and bc > 0:
            print(f"   (defaulting to claude-opus-4-8 would cost ~${oc:.4f} = {oc/bc:.1f}x more)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
