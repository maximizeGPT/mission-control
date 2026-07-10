#!/usr/bin/env python3
"""
ClawRouter — frontier tier (Grok 4.5)
=====================================

Drop-in extension for scripts/claw-router/router.py.

WHY THIS EXISTS
---------------
router.py (ClawRouter v0) routes *routine* sub-tasks to cheap open models
(DeepSeek / Qwen / Moonshot / Minimax). But it has no tier for genuinely
hard work — deep reasoning, tricky debugging, multi-step planning. Those
tasks currently fall through to Claude **Opus** (the single most expensive
option), which is exactly the spend the $200/mo cap is trying to protect.

Ben's Bites (2026-07-09, "Grok x Cursor") reported Grok 4.5 — an
**Opus-class** model (xAI + Cursor), quality "roughly between Opus 4.7 and
4.8", at **~6x cheaper per token than Opus** and **~3x cheaper than
GPT-5.5**, available in Cursor and via API. That makes it the cheapest way
to clear the frontier-quality bar today.

WHAT THIS ADDS
--------------
A `frontier` provider block + `frontier` / `hard_reasoning` task classes.
When merged into router.py, hard tasks route to **Grok 4.5 first** and only
escalate to Opus if Grok is unavailable — instead of defaulting to Opus.

WIRING (one line in router.py, after PROVIDERS / ROUTING_TABLE defined):
    from frontier_tier import register
    register(PROVIDERS, ROUTING_TABLE)

STANDALONE:
    python3 frontier_tier.py --class frontier        # cheapest frontier pick
    python3 frontier_tier.py --savings 30000 8000     # $ saved vs Opus for a call

PRICING NOTE — VERIFY BEFORE TRUSTING NUMBERS
---------------------------------------------
Ben's Bites gave *relative* pricing only (6x cheaper than Opus). Absolute
$/M-token numbers below are DERIVED from an Opus 4.8 reference of
$15 in / $75 out and are placeholders. Confirm against the xAI console
(https://x.ai/api) or OpenRouter before relying on the absolute figures;
the *relative* 6x lever is what the routing decision rests on.
"""

# --- Opus 4.8 reference price ($/M tokens). PLACEHOLDER — verify. ---
OPUS_REF_IN, OPUS_REF_OUT = 15.0, 75.0

# Grok 4.5 derived from Ben's Bites "~6x cheaper than Opus".
_GROK_FACTOR = 1.0 / 6.0
GROK_IN = round(OPUS_REF_IN * _GROK_FACTOR, 3)    # ~2.5
GROK_OUT = round(OPUS_REF_OUT * _GROK_FACTOR, 3)  # ~12.5

# Provider block, same shape as router.py PROVIDERS entries.
FRONTIER_PROVIDERS = {
    "grok": {
        # xAI OpenAI-compatible endpoint; OpenRouter is the fallback route
        # so this works even without a direct xAI account.
        "base_url": "https://api.x.ai/v1",
        "env_key": "XAI_API_KEY",
        "fallback_base_url": "https://openrouter.ai/api/v1",
        "fallback_env_key": "OPENROUTER_API_KEY",
        "models": {
            # ($/M in, $/M out) — DERIVED, verify. quality: Opus 4.7–4.8 class.
            "frontier": ("grok-4.5", GROK_IN, GROK_OUT),
        },
        "best_for": ["hard_reasoning", "planning", "complex_debug", "frontier"],
    },
    # Opus stays registered ONLY as the escalation fallback — never first pick.
    "anthropic": {
        "base_url": "https://api.anthropic.com/v1",
        "env_key": "ANTHROPIC_API_KEY",
        "models": {
            "opus": ("claude-opus-4-8", OPUS_REF_IN, OPUS_REF_OUT),
        },
        "best_for": ["frontier_escalation"],
    },
}

# Task-class → provider order. Grok first, Opus only as escalation.
FRONTIER_ROUTING = {
    "frontier":       [("grok", "frontier"), ("anthropic", "opus")],
    "hard_reasoning": [("grok", "frontier"), ("anthropic", "opus")],
    "planning":       [("grok", "frontier"), ("anthropic", "opus")],
    "complex_debug":  [("grok", "frontier"), ("deepseek", "code")],
}

# Keywords that should escalate an otherwise-routine prompt to the frontier
# tier. Merge into router.py's classify() escalation checks.
FRONTIER_KEYWORDS = [
    "architect", "design the", "root cause", "trace through", "prove",
    "step by step", "multi-step", "plan the", "reason about", "why does",
    "complex", "edge case", "race condition", "refactor the whole",
]


def register(providers: dict, routing_table: dict) -> None:
    """Merge the frontier tier into an existing router.py PROVIDERS /
    ROUTING_TABLE in place. Idempotent."""
    for k, v in FRONTIER_PROVIDERS.items():
        providers.setdefault(k, v)
    for k, v in FRONTIER_ROUTING.items():
        routing_table.setdefault(k, v)


def cheapest_frontier():
    """Return (provider_key, model_key, model_name, in_price, out_price) for
    the cheapest frontier-class option currently registered."""
    best = None
    for pkey, spec in FRONTIER_PROVIDERS.items():
        for mkey, (name, cin, cout) in spec["models"].items():
            # blended est. cost per 1k tokens at a 4:1 in:out ratio
            blended = (cin * 4 + cout * 1) / 5.0
            if best is None or blended < best[0]:
                best = (blended, pkey, mkey, name, cin, cout)
    _, pkey, mkey, name, cin, cout = best
    return pkey, mkey, name, cin, cout


def savings_vs_opus(in_tok: int, out_tok: int):
    """$ saved by routing one call to the cheapest frontier model instead of
    Opus. Returns (opus_cost, grok_cost, saved)."""
    opus = (in_tok / 1e6) * OPUS_REF_IN + (out_tok / 1e6) * OPUS_REF_OUT
    grok = (in_tok / 1e6) * GROK_IN + (out_tok / 1e6) * GROK_OUT
    return round(opus, 5), round(grok, 5), round(opus - grok, 5)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="ClawRouter frontier tier (Grok 4.5)")
    ap.add_argument("--class", dest="klass", choices=list(FRONTIER_ROUTING.keys()),
                    help="Show the routing chain for a frontier task class.")
    ap.add_argument("--savings", nargs=2, type=int, metavar=("IN_TOK", "OUT_TOK"),
                    help="$ saved vs Opus for a call of this token size.")
    args = ap.parse_args()

    pkey, mkey, name, cin, cout = cheapest_frontier()
    print(f"Cheapest frontier pick: {name} ({pkey}/{mkey}) — "
          f"${cin}/M in, ${cout}/M out  [DERIVED, verify]")

    if args.klass:
        chain = FRONTIER_ROUTING[args.klass]
        pretty = " -> ".join(f"{p}/{m}" for p, m in chain)
        print(f"Routing chain for '{args.klass}': {pretty}")

    if args.savings:
        it, ot = args.savings
        opus, grok, saved = savings_vs_opus(it, ot)
        pct = round(100 * saved / opus, 1) if opus else 0.0
        print(f"Call {it} in / {ot} out tok:  Opus ${opus}  vs  Grok ${grok}  "
              f"=> save ${saved} ({pct}% cheaper)")
