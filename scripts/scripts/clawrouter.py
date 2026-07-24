#!/usr/bin/env python3
"""
ClawRouter v0 — cost/balance/intelligence model router for Mohammed's stack.

Why this exists
---------------
Ben's Bites (Jul 21 + Jul 23, 2026) shipped TWO model routers in one week:
Cursor's router ("cost" / "intelligence" / "balance", ~60% cheaper) and Ramp
Router (OpenAI-compatible endpoint, ~30% saved internally). That cost/balance/
intelligence trio is exactly the ClawRouter idea seeded in PROJECTS.md "Future"
and demanded by MISSION.md's hard $200/month API cap. This is v0: a real,
runnable router over the APIs already prefunded in STACK.md (Qwen, Moonshot/Kimi,
Deepseek, Minimax, OpenRouter) with a spend ledger that warns before the cap.

What it does today
------------------
1. Picks the cheapest model that can handle a request, given a tier hint
   (cost | balance | intelligence) OR an auto-classification heuristic.
2. Estimates $ cost per call and books it against a month-to-date ledger.
3. Flags when monthly spend crosses 80% / 100% of the $200 cap.
4. Optionally executes the call against any OpenAI-compatible endpoint
   (all of Mohammed's providers expose one) when keys are in the env.
   With no keys it runs as a pure routing/costing dry-run.

Usage
-----
    # dry-run routing decision + cost estimate
    python clawrouter.py --tier balance --prompt "Summarize this close checklist"
    python clawrouter.py --auto --tokens-in 1200 --tokens-out 800 \
        --prompt "Refactor this n8n webhook node and explain the change"

    # show month-to-date spend vs the $200 cap
    python clawrouter.py --status

    # as a library
    from clawrouter import route, estimate_cost, book_spend
    choice = route(tier="cost", tokens_in=500, tokens_out=300)

Config lives inline (MODEL_CATALOG) — edit prices/models as they change.
Ledger persists to ~/.clawrouter/ledger.json. No secrets are stored here;
API keys are read from the environment only.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
from pathlib import Path

# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------

MONTHLY_CAP_USD = 200.0          # MISSION.md hard cap across ALL API spend
WARN_FRACTION = 0.80             # flag when MTD spend crosses this fraction
LEDGER_PATH = Path(os.path.expanduser("~/.clawrouter/ledger.json"))

# Per-1M-token prices are approximate and PROVIDER-CONFIGURABLE. Update as
# pricing moves. `tier` is the trio from the Cursor/Ramp routers. `endpoint`
# is the OpenAI-compatible base URL; `key_env` is the env var holding its key.
# `ceiling` is a soft capability rank (0-100) used by auto-classification.
MODEL_CATALOG = [
    # --- cost tier: cheap, fast, "good enough" for summaries/extraction ---
    {
        "name": "deepseek-chat",
        "tier": "cost",
        "in_per_m": 0.27, "out_per_m": 1.10,
        "endpoint": "https://api.deepseek.com/v1",
        "key_env": "DEEPSEEK_API_KEY",
        "ceiling": 55,
    },
    {
        "name": "qwen-flash",
        "tier": "cost",
        "in_per_m": 0.15, "out_per_m": 0.60,
        "endpoint": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        "key_env": "QWEN_API_KEY",
        "ceiling": 50,
    },
    # --- balance tier: strong general models at mid price ---
    {
        "name": "moonshot-kimi",
        "tier": "balance",
        "in_per_m": 0.60, "out_per_m": 2.50,
        "endpoint": "https://api.moonshot.ai/v1",
        "key_env": "MOONSHOT_API_KEY",
        "ceiling": 78,
    },
    {
        "name": "qwen-plus",
        "tier": "balance",
        "in_per_m": 0.40, "out_per_m": 1.20,
        "endpoint": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        "key_env": "QWEN_API_KEY",
        "ceiling": 70,
    },
    {
        "name": "minimax-text",
        "tier": "balance",
        "in_per_m": 0.30, "out_per_m": 1.20,
        "endpoint": "https://api.minimax.io/v1",
        "key_env": "MINIMAX_API_KEY",
        "ceiling": 66,
    },
    # --- intelligence tier: hard reasoning / high-stakes client work ---
    {
        "name": "deepseek-reasoner",
        "tier": "intelligence",
        "in_per_m": 0.55, "out_per_m": 2.19,
        "endpoint": "https://api.deepseek.com/v1",
        "key_env": "DEEPSEEK_API_KEY",
        "ceiling": 85,
    },
    {
        "name": "openrouter-frontier",   # e.g. a frontier model via OpenRouter
        "tier": "intelligence",
        "in_per_m": 3.00, "out_per_m": 15.00,
        "endpoint": "https://openrouter.ai/api/v1",
        "key_env": "OPENROUTER_API_KEY",
        "ceiling": 99,
    },
]

# Keywords that push an auto-classified request up a tier.
_HARD_HINTS = re.compile(
    r"\b(prove|reason|architect|debug|refactor|migrat|audit|reconcil|tax|"
    r"gaap|financial statement|month-?end close|legal|strategy|plan the)\b",
    re.I,
)
_CHEAP_HINTS = re.compile(
    r"\b(summari[sz]e|extract|classif|tag|rename|format|list|tl;?dr|"
    r"transcrib|translate)\b",
    re.I,
)


# --------------------------------------------------------------------------
# Core routing
# --------------------------------------------------------------------------

def classify_tier(prompt: str, tokens_in: int, tokens_out: int) -> str:
    """Heuristic auto-classification into cost | balance | intelligence."""
    if _HARD_HINTS.search(prompt or ""):
        return "intelligence"
    if _CHEAP_HINTS.search(prompt or "") and (tokens_in + tokens_out) < 4000:
        return "cost"
    # long context or ambiguous work → balance is the safe default
    if (tokens_in + tokens_out) > 12000:
        return "balance"
    return "balance"


def estimate_cost(model: dict, tokens_in: int, tokens_out: int) -> float:
    """$ cost for a single call at the catalog's per-1M-token prices."""
    return (tokens_in / 1_000_000) * model["in_per_m"] + (
        tokens_out / 1_000_000
    ) * model["out_per_m"]


def route(
    tier: str | None = None,
    prompt: str = "",
    tokens_in: int = 1000,
    tokens_out: int = 700,
    auto: bool = False,
) -> dict:
    """Return the chosen model + cost estimate. Does not call any API."""
    if auto or not tier:
        tier = classify_tier(prompt, tokens_in, tokens_out)
    if tier not in {"cost", "balance", "intelligence"}:
        raise ValueError(f"unknown tier: {tier!r}")

    candidates = [m for m in MODEL_CATALOG if m["tier"] == tier]
    if not candidates:
        raise RuntimeError(f"no models configured for tier {tier!r}")

    # cheapest capable model wins: rank by estimated cost, break ties by ceiling
    ranked = sorted(
        candidates,
        key=lambda m: (estimate_cost(m, tokens_in, tokens_out), -m["ceiling"]),
    )
    chosen = ranked[0]
    return {
        "tier": tier,
        "model": chosen["name"],
        "endpoint": chosen["endpoint"],
        "key_env": chosen["key_env"],
        "has_key": bool(os.environ.get(chosen["key_env"])),
        "est_cost_usd": round(estimate_cost(chosen, tokens_in, tokens_out), 6),
        "alternatives": [m["name"] for m in ranked[1:]],
    }


# --------------------------------------------------------------------------
# Spend ledger vs the $200 cap
# --------------------------------------------------------------------------

def _load_ledger() -> dict:
    if LEDGER_PATH.exists():
        try:
            return json.loads(LEDGER_PATH.read_text())
        except json.JSONDecodeError:
            pass
    return {}


def _month_key() -> str:
    return _dt.date.today().strftime("%Y-%m")


def book_spend(amount_usd: float, model: str) -> dict:
    """Record a spend against the current month; return the cap status."""
    ledger = _load_ledger()
    month = _month_key()
    bucket = ledger.setdefault(month, {"total": 0.0, "by_model": {}})
    bucket["total"] = round(bucket["total"] + amount_usd, 6)
    bucket["by_model"][model] = round(
        bucket["by_model"].get(model, 0.0) + amount_usd, 6
    )
    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    LEDGER_PATH.write_text(json.dumps(ledger, indent=2))
    return cap_status()


def cap_status() -> dict:
    ledger = _load_ledger()
    mtd = ledger.get(_month_key(), {}).get("total", 0.0)
    frac = mtd / MONTHLY_CAP_USD if MONTHLY_CAP_USD else 0.0
    if frac >= 1.0:
        level = "OVER_CAP"
    elif frac >= WARN_FRACTION:
        level = "WARN"
    else:
        level = "OK"
    return {
        "month": _month_key(),
        "spent_usd": round(mtd, 4),
        "cap_usd": MONTHLY_CAP_USD,
        "fraction": round(frac, 4),
        "level": level,
    }


# --------------------------------------------------------------------------
# Optional execution against the chosen OpenAI-compatible endpoint
# --------------------------------------------------------------------------

def execute(choice: dict, messages: list[dict], max_tokens: int = 800):
    """Call the chosen provider if its key is present. Requires `openai` pkg.
    Returns the response text, or None in dry-run (no key / no lib)."""
    if not choice["has_key"]:
        return None
    try:
        from openai import OpenAI  # optional dependency
    except ImportError:
        print("[clawrouter] `pip install openai` to actually execute calls.",
              file=sys.stderr)
        return None
    client = OpenAI(
        base_url=choice["endpoint"],
        api_key=os.environ[choice["key_env"]],
    )
    resp = client.chat.completions.create(
        model=choice["model"], messages=messages, max_tokens=max_tokens,
    )
    return resp.choices[0].message.content


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def _main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="ClawRouter v0 — cheap-first model router")
    p.add_argument("--tier", choices=["cost", "balance", "intelligence"])
    p.add_argument("--auto", action="store_true", help="auto-classify the tier")
    p.add_argument("--prompt", default="")
    p.add_argument("--tokens-in", type=int, default=1000)
    p.add_argument("--tokens-out", type=int, default=700)
    p.add_argument("--book", action="store_true",
                   help="record the estimated cost against the monthly ledger")
    p.add_argument("--run", action="store_true",
                   help="actually call the provider if its key is in env")
    p.add_argument("--status", action="store_true",
                   help="print month-to-date spend vs the $200 cap and exit")
    args = p.parse_args(argv)

    if args.status:
        print(json.dumps(cap_status(), indent=2))
        return 0

    choice = route(
        tier=args.tier, prompt=args.prompt,
        tokens_in=args.tokens_in, tokens_out=args.tokens_out, auto=args.auto,
    )
    print(json.dumps(choice, indent=2))

    if args.book:
        status = book_spend(choice["est_cost_usd"], choice["model"])
        print("\nledger:", json.dumps(status))
        if status["level"] != "OK":
            print(f"⚠️  spend at {status['fraction']*100:.0f}% of the "
                  f"${MONTHLY_CAP_USD:.0f} cap ({status['level']})",
                  file=sys.stderr)

    if args.run:
        out = execute(choice, [{"role": "user", "content": args.prompt}],
                      max_tokens=args.tokens_out)
        if out is None:
            print("\n[dry-run: no API key for "
                  f"{choice['key_env']} — routing decision only]")
        else:
            print("\n--- response ---\n" + out)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
